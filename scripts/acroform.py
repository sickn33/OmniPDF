"""Inspect or fill ordinary editable AcroForms locally. Requires pikepdf with pikepdf.form."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

try:
    import pikepdf as pdf
    from pikepdf.form import (CheckboxField, ChoiceField, ExtendedAppearanceStreamGenerator,
                              Form, RadioButtonGroup, TextField)
except ImportError:
    sys.exit("Use a Python environment with pikepdf.form and ExtendedAppearanceStreamGenerator installed.")

from rewrite_pdf import check_rewrite_eligibility
from publish_pdf import publish_new


def scalar(value):
    return None if value is None else str(value)


def describe(document):
    acroform = document.Root.get("/AcroForm")
    result = {"xfa": acroform is not None and "/XFA" in acroform, "fields": []}
    if acroform is None:
        return result
    form = Form(document)
    # qpdf may enumerate fields in a different order after a save. Inventory is
    # keyed by qualified name; page /Annots supplies the separate widget order.
    names = {field.fully_qualified_name for field in document.acroform.fields}
    for name in sorted(names):
        if len(document.acroform.get_fields_with_qualified_name(name)) != 1:
            result["fields"].append({"name": name, "type": "ambiguous duplicate fields"})
            continue
        field = form[name]
        row = {"name": name, "type": type(field).__name__, "read_only": field.is_read_only,
               "required": field.is_required, "value": scalar(field.get_inheritable_field_value("/V")),
               "default": scalar(field.get_inheritable_field_value("/DV"))}
        if isinstance(field, ChoiceField):
            row["options"] = [{"export": str(opt.export_value), "label": str(opt.display_value)} for opt in field.options]
        elif isinstance(field, (RadioButtonGroup, CheckboxField)):
            row["states"] = sorted(str(state) for state in field.states)
        result["fields"].append(row)
    return result


def display_text(text):
    if not isinstance(text, str) or any(ord(char) < 32 and char != "\n" for char in text):
        raise ValueError("Text or choice values must be strings without control characters.")
    try:
        text.encode("cp1252")
    except UnicodeEncodeError:
        raise ValueError("This appearance generator supports Western text. Use a font-aware native editor.") from None


def fill_one(document, form, name, value):
    fields = document.acroform.get_fields_with_qualified_name(name)
    if not fields:
        raise ValueError(f"Unknown field: {name}")
    if len(fields) != 1:
        raise ValueError(f"Ambiguous field: {name}")
    field = form[name]
    if field.is_read_only:
        raise ValueError(f"Field is ambiguous or read-only: {name}")
    if isinstance(field, TextField):
        if field.is_password or field.is_rich_text or field.is_file_select:
            raise ValueError(f"Specialized text field requires its native workflow: {name}")
        display_text(value)
        if ((field.max_length is not None and len(value) > field.max_length)
                or ("\n" in value and not field.is_multiline)):
            raise ValueError(f"Text does not fit the field's length or line constraints: {name}")
        field.value = value
        if field.is_multiline:
            # Some pikepdf versions emit PDF strings instead of names in a new form XObject.
            native = document.acroform.get_fields_with_qualified_name(name)[0]
            for widget in document.acroform.get_annotations_for_field(native):
                stream = widget.obj.get("/AP", {}).get("/N")
                if isinstance(stream, pdf.Stream):
                    for key, token in (("/Type", "XObject"), ("/Subtype", "Form")):
                        if isinstance(stream.get(key), pdf.String) and str(stream[key]) == token:
                            stream[key] = pdf.Name("/" + token)
    elif isinstance(field, ChoiceField):
        if field.is_multiselect or not field.is_combobox:
            raise ValueError(f"Only single-select combo boxes are supported: {name}")
        options = [opt for opt in field.options if str(opt.export_value) == value]
        if len(options) != 1:
            raise ValueError(f"Supply one unambiguous listed export string for: {name}")
        option = options[0]
        display_text(str(option.display_value))
        # qpdf renders /V as text for combos. Generate the label appearance first,
        # then restore the actual export string and its index without changing /DV.
        native = document.acroform.get_fields_with_qualified_name(name)[0]
        native.obj.V = pdf.String(str(option.display_value))
        form.generate_appearances.generate_choice(native)
        native.obj.V = pdf.String(str(option.export_value))
        native.obj.I = pdf.Array([next(i for i, opt in enumerate(field.options)
                                       if opt.export_value == option.export_value)])
    elif isinstance(field, CheckboxField):
        if not isinstance(value, bool):
            raise ValueError(f"Checkbox expects true or false: {name}")
        if len([state for state in field.states if state != pdf.Name.Off]) != 1:
            raise ValueError(f"Checkbox has ambiguous appearance states: {name}")
        field.checked = value
        if field.checked != value or field.obj.get("/AS") != field.obj.get("/V"):
            raise ValueError(f"Checkbox value and appearance disagree: {name}")
    elif isinstance(field, RadioButtonGroup):
        if not isinstance(value, str) or not value:
            raise ValueError(f"Radio group expects an on-state name: {name}")
        state = pdf.Name("/" + value.lstrip("/"))
        matches = [kid for kid in field.obj.Kids if state in kid.AP.N]
        if state == pdf.Name.Off or state not in field.states or len(matches) != 1:
            raise ValueError(f"Unknown or ambiguous on-state for radio group: {name}")
        field.value = state
        if field.value != state or any(kid.get("/AS") != (state if state in kid.AP.N else pdf.Name.Off)
                                       or kid.get("/V", state) != state for kid in field.obj.Kids):
            raise ValueError(f"Inconsistent radio group or widget state: {name}")
    else:
        raise ValueError(f"Unsupported field type for filling: {name}")
    if isinstance(field, (TextField, ChoiceField)):
        native = document.acroform.get_fields_with_qualified_name(name)[0]
        if str(native.obj.get("/V")) != value:
            raise ValueError(f"Saved value differs from requested value: {name}")
        widgets = document.acroform.get_annotations_for_field(native)
        if not widgets or any(not isinstance(annotation.obj.get("/AP", {}).get("/N"), pdf.Stream)
                              for annotation in widgets):
            raise ValueError(f"Could not generate normal appearances for: {name}")


def read_values(path):
    def unique(pairs):
        values = {}
        for key, value in pairs:
            if key in values:
                raise ValueError(f"Duplicate field in JSON: {key}")
            values[key] = value
        return values

    if path == "-":
        values = json.loads(sys.stdin.buffer.read().decode("utf-8"), object_pairs_hook=unique)
    else:
        with Path(path).open(encoding="utf-8") as stream:
            values = json.load(stream, object_pairs_hook=unique)
    if not isinstance(values, dict) or not values:
        raise ValueError("Expected a nonempty JSON object keyed by fully qualified field name.")
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("inspect").add_argument("source", type=Path)
    fill = sub.add_parser("fill")
    fill.add_argument("source", type=Path)
    fill.add_argument("output", type=Path)
    fill.add_argument("--values", required=True, help="UTF-8 JSON file, or - for stdin")
    args = parser.parse_args()
    if args.action == "inspect":
        with pdf.open(args.source) as document:
            print(json.dumps(describe(document), indent=2))
        return
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("Destination exists. Supply a new path.")
    check_rewrite_eligibility(args.source.resolve(strict=True))
    values = read_values(args.values)
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        candidate = Path(temp) / "filled.pdf"
        with pdf.open(args.source) as document:
            inventory = describe(document)
            if inventory["xfa"] or not inventory["fields"]:
                raise ValueError("Requires an ordinary AcroForm with fields.")
            form = Form(document, generate_appearances=ExtendedAppearanceStreamGenerator)
            defaults = {row["name"]: row.get("default") for row in inventory["fields"]}
            for name, value in values.items():
                fill_one(document, form, name, value)
            expected = describe(document)
            document.save(candidate)
        with pdf.open(candidate) as reopened:
            actual = describe(reopened)
            if actual != expected or defaults != {row["name"]: row.get("default") for row in actual["fields"]}:
                raise ValueError("Reopened fields or reset defaults do not match.")
        publish_new(candidate, args.output, mode=0o600)
    print("Saved editable form. Reopen and inspect the rendered entries at reading size.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, TypeError, AttributeError, RuntimeError, pdf.PdfError) as error:
        sys.exit(f"Form operation failed: {error}")
