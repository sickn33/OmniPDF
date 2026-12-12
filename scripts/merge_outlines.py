"""Merge complete PDFs and keep each document's outline hierarchy and destinations."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import sys
import tempfile

from pikepdf import Array, Dictionary, Name, NameTree, OutlineItem, Pdf, PdfError, String

from publish_pdf import publish_new
from rewrite_pdf import check_rewrite_eligibility


def destination(value, source, pages):
    if isinstance(value, Name):
        value = source.Root.Dests[str(value)]
    elif isinstance(value, String):
        value = NameTree(source.Root.Names.Dests)[str(value)]
    if isinstance(value, Dictionary):
        value = value.D
    if not isinstance(value, Array) or len(value) < 2:
        raise ValueError('Expected an explicit local outline destination')
    if not isinstance(value[0], Dictionary) or value[0].objgen not in pages:
        raise ValueError('Outline destination does not refer to a page in its source')
    if any(isinstance(item, (Array, Dictionary)) for item in list(value)[1:]):
        raise ValueError('Unsupported object in an outline destination')
    return Array([pages[value[0].objgen], *list(value)[1:]])


def copy_item(item, source, output, pages):
    if item.obj.get('/First') is not None and not item.children:
        raise ValueError('Unsupported or too deeply nested outline children')
    mapped = None
    action = None
    if item.destination is not None:
        mapped = destination(item.destination, source, pages)
    elif item.action is not None:
        if '/Next' in item.action:
            raise ValueError('Outline action chains require manual review')
        kind = item.action.get('/S')
        if kind == Name.GoTo:
            action = Dictionary(S=Name.GoTo, D=destination(item.action.D, source, pages))
        elif kind == Name.URI and not source.Root.get('/URI'):
            action = output.copy_foreign(source.make_indirect(item.action))
        else:
            raise ValueError(f'Unsupported outline action {kind}')
    copy = OutlineItem(item.title, destination=mapped, action=action)
    copy.is_closed = item.is_closed
    copy.obj = output.make_indirect(Dictionary())
    for key in ('/C', '/F'):
        if key in item.obj:
            value = item.obj[key]
            copy.obj[key] = Array(list(value)) if isinstance(value, Array) else value
    copy.children = [copy_item(child, source, output, pages) for child in item.children]
    return copy


def merge(sources, output_file):
    with Pdf.new() as output, ExitStack() as sources_stack:
        with output.open_outline(max_depth=256, strict=True) as final_outline:
            for path in sources:
                check_rewrite_eligibility(path)
                source = sources_stack.enter_context(Pdf.open(path))
                if '/StructTreeRoot' in source.Root or any(
                        '/StructParents' in page.obj for page in source.pages):
                    print(f'Warning: {path} contains structure information. '
                          'Outline merge discards the logical structure, document language '
                          'and title. Recheck accessibility before using the result.', file=sys.stderr)
                offset = len(output.pages)
                output.pages.extend(source.pages)
                pages = {page.obj.objgen: output.pages[offset + index].obj
                         for index, page in enumerate(source.pages)}
                # Read the outline without triggering a save on the input.
                source_outline = source.open_outline(max_depth=256, strict=True)
                final_outline.root.extend(copy_item(item, source, output, pages) for item in source_outline.root)
        with tempfile.TemporaryDirectory(prefix='omnipdf-merge-') as scratch:
            candidate = Path(scratch) / 'candidate.pdf'
            output.save(candidate)
            publish_new(candidate, output_file)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('sources', type=Path, nargs='+')
    args = parser.parse_args()
    if len(args.sources) < 2:
        parser.error('Supply at least two input PDFs')
    try:
        merge(args.sources, args.output)
        return 0
    except (OSError, RuntimeError, TypeError, ValueError, KeyError, PdfError) as error:
        print(f'Merge incomplete: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
