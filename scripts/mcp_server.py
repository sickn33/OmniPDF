"""Expose OmniPDF's local authoring and delivery helpers over MCP stdio."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from authoring_config import theme_names
from source_register import project_file
from typeset import PROFILES, list_charts, list_components, list_fonts, list_themes

SCRIPTS = Path(__file__).resolve().parent


def server_for(root):
    try:
        from mcp.server.fastmcp import FastMCP, Image
        from mcp.types import ToolAnnotations
    except ImportError as error:
        raise ValueError("Install the optional mcp package for the stdio adapter.") from error
    server = FastMCP("OmniPDF", instructions="Use project-relative paths. Review PDF previews before delivery.")
    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    server.tool(annotations=read_only)(list_themes)
    server.tool(annotations=read_only)(list_fonts)
    server.tool(annotations=read_only)(list_charts)
    server.tool(annotations=read_only)(list_components)

    def invoke(script, *args):
        process = subprocess.run([sys.executable, SCRIPTS / script, *args], cwd=root,
                                 capture_output=True, encoding="utf-8", timeout=210)
        if process.returncode:
            raise ValueError(process.stderr.strip() or process.stdout.strip() or f"{script} failed")
        return process.stdout

    @server.tool()
    def profiles() -> dict:
        """List Markdown layout profiles and shared palettes."""
        return {"profiles": list(PROFILES), "themes": [*theme_names(), "auto"]}

    @server.tool()
    def doctor() -> dict:
        """Locate publication and rendering tools in the server's environment."""
        return json.loads(invoke("doctor.py", "--json"))

    @server.tool()
    def render(source: str, output: str, profile: str = "report", theme: str | None = None,
               brand: str | None = None, brief: str | None = None, engine: str = "auto",
               publication: bool = True, accent: str | None = None, paper: str | None = None,
               orientation: str | None = None, margin: str | None = None, font_size: float | None = None,
               line_height: float | None = None, heading_font: str | None = None, body_font: str | None = None,
               mono_font: str | None = None, font_dir: str | None = None, ink: str | None = None,
               muted: str | None = None, paper_color: str | None = None, surface: str | None = None,
               border: str | None = None) -> dict:
        """Create a fresh PDF with the same authoring and QA checks as the CLI."""
        manuscript, candidate = project_file(root, source), project_file(root, output)
        command = [manuscript, candidate, "--workspace-root", root, "--profile", profile, "--engine", engine]
        if publication:
            command.extend(("--quality", "publication"))
        options = {"theme": theme, "accent": accent, "paper": paper, "orientation": orientation,
                   "margin": margin, "font-size": font_size, "line-height": line_height,
                   "heading-font": heading_font, "body-font": body_font, "mono-font": mono_font,
                   "ink": ink, "muted": muted, "paper-color": paper_color, "surface": surface, "border": border}
        for name, value in options.items():
            if value is not None:
                command.extend((f"--{name}", str(value)))
        for name, value in (("brand", brand), ("brief", brief), ("font-dir", font_dir)):
            if value is not None:
                command.extend((f"--{name}", project_file(root, value)))
        invoke("typeset.py", *command)
        if publication or brief:
            qa = candidate.with_suffix(".qa.json")
            data = json.loads(qa.read_text(encoding="utf-8"))
            return {"status": data["status"], "pdf": output, "qa": qa.relative_to(root).as_posix(),
                    "pages": data["pages"], "checks": data["checks"]}
        return {"pdf": output, "status": "draft"}

    @server.tool()
    def preview(path: str) -> Image:
        """Read a QA page PNG so it can be visually inspected."""
        file = project_file(root, path)
        if file.suffix.lower() != ".png" or not file.name.startswith("page-") or file.stat().st_size > 8_000_000:
            raise ValueError("Choose an existing preview page PNG under the project.")
        return Image(path=file)

    @server.tool()
    def check_delivery(pdf: str, qa: str, review: str, preview_directory: str) -> dict:
        """Verify a reviewed PDF against its QA report and artifact hashes."""
        return json.loads(invoke("check_delivery.py", project_file(root, pdf), project_file(root, qa),
                                 "--review", project_file(root, review),
                                 "--preview-dir", project_file(root, preview_directory)))

    @server.tool()
    def theme_specimen(output: str, style: str | None = None, themes: list[str] | None = None) -> dict:
        """Build a visual PDF swatch catalog of OmniPDF themes under the project."""
        command = [project_file(root, output)]
        if style is not None:
            command.extend(("--style", style))
        if themes:
            command.extend(("--themes", *themes))
        return json.loads(invoke("theme_specimen.py", *command))

    @server.tool()
    def chart_specimen(output: str, theme: str = "executive", types: list[str] | None = None) -> dict:
        """Build a visual PDF specimen of OmniPDF's deterministic CSV chart types under the project."""
        command = [project_file(root, output), "--theme", theme]
        if types:
            command.extend(("--types", *types))
        return json.loads(invoke("chart_specimen.py", *command))

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    try:
        root = args.workspace.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Use an existing project directory.")
        server_for(root).run(transport="stdio")
    except (OSError, ValueError) as error:
        parser.exit(1, f"OmniPDF MCP: {error}\n")


if __name__ == "__main__":
    main()
