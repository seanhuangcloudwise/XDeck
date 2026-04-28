"""PPT Generation — shared CLI utility.

Query templates/layouts, or launch a per-project generator from ppts/<name>/.

Usage:
    python generate.py --list-templates
    python generate.py --template light-purple --list-layouts
    python generate.py --run <ppt-name>          # runs ppts/<name>/generate.py

Per-project structure (under ppts/):
    ppts/<name>/
      generate.py      # project-specific orchestrator
            slides.yaml      # slide content config
      <name>.pptx      # generated output
"""

import argparse
import json
import sys
from pathlib import Path

import yaml

# Resolve project paths
PROJECT_ROOT = Path(__file__).resolve().parent
TEMPLATE_DOMAIN = PROJECT_ROOT / "services" / "template-domain"

# Add app-core to path
sys.path.insert(0, str(PROJECT_ROOT / "services" / "app-core"))
from pptx_engine import TemplateManifest, PptxGenerator


def find_template(template_id: str) -> TemplateManifest:
    """Resolve template ID to manifest."""
    manifest_path = TEMPLATE_DOMAIN / template_id / "manifest.json"
    if not manifest_path.exists():
        available = [d.name for d in TEMPLATE_DOMAIN.iterdir() if d.is_dir() and (d / "manifest.json").exists()]
        raise FileNotFoundError(
            f"Template '{template_id}' not found at {manifest_path}\n"
            f"Available templates: {', '.join(available)}"
        )
    return TemplateManifest(manifest_path)


def _compute_content_area(manifest: TemplateManifest, layout_file: str) -> dict[str, int]:
    """Compute safe content area between header and footer for the given layout."""
    slide_w = 12192000
    slide_h = 6858000
    side_padding = 280000
    top_padding = 100000
    bottom_padding = 100000

    header_bottom = 520000
    layout = manifest.get_layout_by_file(layout_file)
    if layout:
        for ph in layout.get("placeholders", []):
            if ph.get("phType") == "title" and "y" in ph and "cy" in ph:
                header_bottom = int(ph["y"]) + int(ph["cy"]) + top_padding
                break

    footer_top = slide_h - 320000 - bottom_padding
    if footer_top <= header_bottom + 300000:
        header_bottom = 520000
        footer_top = slide_h - 420000

    return {
        "x": side_padding,
        "y": header_bottom,
        "width": slide_w - side_padding * 2,
        "height": max(1000000, footer_top - header_bottom),
    }


def _normalize_slide_specs(slide_specs: list[dict], default_layout: str) -> list[dict]:
    normalized: list[dict] = []
    for slide in slide_specs:
        normalized.append(
            {
                "layout": slide.get("layout") or default_layout,
                "content": slide.get("content", {}),
                "shapes": slide.get("shapes", []),
                "meta": slide.get("meta", {}),
            }
        )
    return normalized


def _detect_diagram_type(data_file: Path) -> str:
    with open(data_file, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    diagram_type = raw.get("diagram_type")
    if not diagram_type:
        raise ValueError(f"diagram_type missing in {data_file}")
    return str(diagram_type)


def _run_unified_data_mode(
    data_file: Path,
    output_file: Path,
    template_id: str,
    default_layout: str,
) -> int:
    diagram_type = _detect_diagram_type(data_file)

    if diagram_type == "business-process":
        type_dir = PROJECT_ROOT / "services" / "diagram-domain" / "archimate" / "business-process"
    elif diagram_type == "archimate-view":
        type_dir = PROJECT_ROOT / "services" / "diagram-domain" / "archimate" / "archimate-view"
    else:
        raise ValueError(f"Unsupported diagram_type '{diagram_type}'. Supported: business-process, archimate-view")

    # Ensure type-local imports resolve (ingest.py imports contract.py etc.)
    sys.path.insert(0, str(type_dir.parent))
    sys.path.insert(0, str(type_dir))

    import importlib.util

    # Clear ambiguous short module names to avoid cross-type collisions
    # when unified mode is invoked multiple times in one process.
    for name in [
        "contract", "ingest", "page_builder", "layout", "partition",
        "render", "layering", "presets",
    ]:
        if name in sys.modules:
            del sys.modules[name]

    ingest_spec = importlib.util.spec_from_file_location(f"_{diagram_type}_ingest_mod", type_dir / "ingest.py")
    page_builder_spec = importlib.util.spec_from_file_location(f"_{diagram_type}_page_builder_mod", type_dir / "page_builder.py")
    if ingest_spec is None or ingest_spec.loader is None:
        raise RuntimeError(f"Cannot load ingest module from {type_dir / 'ingest.py'}")
    if page_builder_spec is None or page_builder_spec.loader is None:
        raise RuntimeError(f"Cannot load page_builder module from {type_dir / 'page_builder.py'}")

    ingest_mod = importlib.util.module_from_spec(ingest_spec)
    page_builder_mod = importlib.util.module_from_spec(page_builder_spec)
    ingest_spec.loader.exec_module(ingest_mod)
    page_builder_spec.loader.exec_module(page_builder_mod)

    manifest = find_template(template_id)
    content_area = _compute_content_area(manifest, default_layout)

    document = ingest_mod.load_document(data_file)
    slide_specs = _normalize_slide_specs(
        page_builder_mod.build_slide_specs(document, content_area=content_area),
        default_layout=default_layout,
    )

    print(f"[unified] diagram_type={diagram_type}")
    print(f"  Template   : {manifest.template_id}")
    print(f"  Data       : {data_file}")
    print(f"  Output     : {output_file}")
    print(f"  ContentArea: {content_area}")

    generator = PptxGenerator(manifest)
    result = generator.generate(slide_specs, output_file)
    print(f"  Done       : {result}")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="XDeck PPT generation — shared CLI utility",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Templates: services/template-domain/<id>/manifest.json
Projects:  ppts/<name>/generate.py + slides.yaml → <name>.pptx
""",
    )
    parser.add_argument(
        "--template", "-t",
        help="Template ID (e.g. light-purple, light-cyan)",
    )
    parser.add_argument(
        "--list-layouts",
        action="store_true",
        help="List available layouts for --template and exit",
    )
    parser.add_argument(
        "--list-templates",
        action="store_true",
        help="List available templates and exit",
    )
    parser.add_argument(
        "--list-ppts",
        action="store_true",
        help="List existing PPT projects under ppts/ and exit",
    )
    parser.add_argument(
        "--run",
        metavar="PPT_NAME",
        help="Run ppts/<PPT_NAME>/generate.py",
    )
    parser.add_argument(
        "--run-data",
        metavar="YAML_PATH",
        help="Run unified pipeline from a data YAML (auto-detect diagram_type)",
    )
    parser.add_argument(
        "--replicate",
        action="store_true",
        help="Run image replication workflow (phase 1 MVP)",
    )
    parser.add_argument(
        "--replicate-input",
        nargs="*",
        metavar="IMG_PATH",
        help="Input image paths for --replicate (single or multiple)",
    )
    parser.add_argument(
        "--replicate-ir",
        metavar="IR_PATH",
        help="IR file for --replicate (.json/.yaml)",
    )
    parser.add_argument(
        "--output",
        metavar="PPTX_PATH",
        help="Output PPTX path for --run-data/--replicate",
    )
    parser.add_argument(
        "--layout",
        default="slideLayout3.xml",
        help="Default layout file used by --run-data (default: slideLayout3.xml)",
    )
    parser.add_argument(
        "--replicate-slide-width",
        type=int,
        default=12192000,
        help="Slide width in EMU for --replicate (default: 12192000)",
    )
    parser.add_argument(
        "--replicate-slide-height",
        type=int,
        default=6858000,
        help="Slide height in EMU for --replicate (default: 6858000)",
    )
    parser.add_argument(
        "--replicate-background",
        default="FFFFFF",
        help="Background color hex for --replicate (default: FFFFFF)",
    )
    parser.add_argument(
        "--vision-provider",
        default="claude",
        help="Vision provider for --replicate: claude | openai (default: claude)",
    )
    parser.add_argument(
        "--no-enhance-connectors",
        action="store_true",
        help="Disable connector enhancement for --replicate (enabled by default)",
    )
    parser.add_argument(
        "--no-enhance-shapes",
        action="store_true",
        help="Disable shape color/border enhancement for --replicate (enabled by default)",
    )
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="Use legacy monolithic orchestrator instead of staged pipeline for --replicate",
    )
    parser.add_argument(
        "--replicate-model-profile",
        default="quality",
        choices=["quality", "balanced"],
        help="Model routing profile for --replicate (default: quality)",
    )
    parser.add_argument(
        "--replicate-llm-mode",
        default="copilot",
        choices=["copilot", "local", "external"],
        help="LLM routing mode for --replicate (default: copilot)",
    )
    parser.add_argument(
        "--replicate-copilot-artifact",
        metavar="JSON_PATH",
        help="Structured extraction JSON produced by Copilot agent for --replicate",
    )
    args = parser.parse_args()

    ppts_dir = PROJECT_ROOT / "ppts"

    # --list-templates
    if args.list_templates:
        print("Available templates:")
        for d in sorted(TEMPLATE_DOMAIN.iterdir()):
            if d.is_dir() and (d / "manifest.json").exists():
                m = TemplateManifest(d / "manifest.json")
                print(f"  {d.name}: {len(m.layouts)} layouts, source: {m.source_pptx.name}")
        return

    # --list-ppts
    if args.list_ppts:
        print("PPT projects (ppts/):")
        if ppts_dir.exists():
            for d in sorted(ppts_dir.iterdir()):
                if d.is_dir() and (d / "generate.py").exists():
                    pptx_files = list(d.glob("*.pptx"))
                    status = f"✓ {pptx_files[0].name}" if pptx_files else "○ not generated"
                    print(f"  {d.name}/  {status}")
        else:
            print("  (no ppts/ directory)")
        return

    # --template + --list-layouts
    if args.list_layouts:
        if not args.template:
            print("Error: --list-layouts requires --template", file=sys.stderr)
            sys.exit(1)
        manifest = find_template(args.template)
        print(manifest.list_layouts_summary())
        return

    # --run <name>
    if args.run:
        project_dir = ppts_dir / args.run
        gen_script = project_dir / "generate.py"
        if not gen_script.exists():
            print(f"Error: {gen_script} not found", file=sys.stderr)
            if ppts_dir.exists():
                available = [d.name for d in ppts_dir.iterdir() if d.is_dir() and (d / "generate.py").exists()]
                if available:
                    print(f"Available projects: {', '.join(available)}", file=sys.stderr)
            sys.exit(1)

        import subprocess
        result = subprocess.run(
            [sys.executable, str(gen_script)],
            cwd=str(project_dir),
        )
        sys.exit(result.returncode)

    # --replicate
    if args.replicate:
        if not args.replicate_input and not args.replicate_ir:
            print("Error: --replicate requires --replicate-input or --replicate-ir", file=sys.stderr)
            sys.exit(1)

        if args.output:
            output_file = Path(args.output).expanduser().resolve()
        else:
            output_file = (PROJECT_ROOT / "ppts" / "image-replication-mvp" / "output.pptx").resolve()

        if args.legacy:
            # Legacy path: monolithic orchestrator
            from orchestrators.image_replication_orchestrator import ImageReplicationOrchestrator

            orchestrator = ImageReplicationOrchestrator(vision_provider=args.vision_provider)
            try:
                result = orchestrator.run(
                    output_path=output_file,
                    image_paths=args.replicate_input,
                    ir_path=args.replicate_ir,
                    slide_width=args.replicate_slide_width,
                    slide_height=args.replicate_slide_height,
                    background_color=args.replicate_background,
                    enhance_connectors=not args.no_enhance_connectors,
                    enhance_shapes=not args.no_enhance_shapes,
                )
            except Exception as e:
                print(f"Error: {e}", file=sys.stderr)
                sys.exit(1)

            print(f"[replicate] Done (legacy): {result}")
        else:
            # New default: staged pipeline
            from workflows.image_replication.pipeline import run_image_replication

            try:
                report = run_image_replication(
                    output_path=output_file,
                    image_paths=args.replicate_input,
                    ir_path=args.replicate_ir,
                    copilot_artifact_path=args.replicate_copilot_artifact,
                    slide_width=args.replicate_slide_width,
                    slide_height=args.replicate_slide_height,
                    background_color=args.replicate_background,
                    enhance_shapes=not args.no_enhance_shapes,
                    enhance_connectors=not args.no_enhance_connectors,
                    model_profile=args.replicate_model_profile,
                    llm_mode=args.replicate_llm_mode,
                )
            except Exception as e:
                print(f"Error: {e}", file=sys.stderr)
                sys.exit(1)

            status = report.status.value
            print(f"[replicate] Done (pipeline): status={status}, run_id={report.run_id}, elapsed={report.elapsed_ms:.0f}ms")
            if status == "fail":
                sys.exit(1)

        sys.exit(0)

    # --run-data <yaml>
    if args.run_data:
        data_file = Path(args.run_data).expanduser().resolve()
        if not data_file.exists():
            print(f"Error: data file not found: {data_file}", file=sys.stderr)
            sys.exit(1)
        if not args.template:
            print("Error: --run-data requires --template", file=sys.stderr)
            sys.exit(1)

        if args.output:
            output_file = Path(args.output).expanduser().resolve()
        else:
            output_file = data_file.with_suffix(".pptx")

        try:
            rc = _run_unified_data_mode(
                data_file=data_file,
                output_file=output_file,
                template_id=args.template,
                default_layout=args.layout,
            )
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)
        sys.exit(rc)

    parser.print_help()


if __name__ == "__main__":
    main()
