"""Rechnung2X demo: German PDF invoice -> validated XRechnung XML.

Run locally:  python app.py   (then open http://127.0.0.1:7860)
"""
import tempfile
from pathlib import Path

import gradio as gr

from src.service import DEFAULT_MODEL, convert_pdf

SAMPLES = sorted(str(p) for p in Path("demo/samples").glob("*.pdf"))

STATUS = {
    "accepted": "✅ **Valid XRechnung**: accepted by the official KoSIT validator.",
    "kosit_rejected": "❌ **XML built, but rejected by KoSIT.** See the errors below.",
    "schema_invalid": "⚠️ **Extraction failed the consistency checks.** "
                      "The invoice needs human review (no XML produced).",
    "no_json": "⚠️ **The model returned no usable data.**",
    "xml_built": "ℹ️ XML built; the validator is not available in this environment.",
}


def run(pdf_path):
    if not pdf_path:
        return "Upload a PDF invoice or pick an example.", None, "", None
    res = convert_pdf(Path(pdf_path))

    status = STATUS[res.stage] + f"\n\nModel: `{DEFAULT_MODEL}` · LLM time: {res.latency_s:.1f} s"
    if res.errors:
        status += "\n\n**Errors:**\n" + "\n".join(f"- {e}" for e in res.errors[:8])
    if res.warnings:
        status += "\n\n**Warnings:**\n" + "\n".join(f"- {w}" for w in res.warnings[:5])

    xml_text, xml_file = "", None
    if res.xml:
        xml_text = res.xml.decode("utf-8")
        xml_file = str(Path(tempfile.mkdtemp()) / "xrechnung.xml")
        Path(xml_file).write_bytes(res.xml)
    return status, res.data, xml_text, xml_file


with gr.Blocks(title="Rechnung2X") as demo:
    gr.Markdown(
        "# Rechnung2X\n"
        "German PDF invoice → EN 16931 / XRechnung e-invoice, checked by the official "
        "KoSIT validator. A technical prototype, not a compliance product."
    )
    with gr.Row():
        with gr.Column(scale=1):
            pdf = gr.File(label="PDF invoice", file_types=[".pdf"], type="filepath")
            button = gr.Button("Convert", variant="primary")
            if SAMPLES:
                gr.Examples(SAMPLES, inputs=pdf, label="Synthetic examples")
        with gr.Column(scale=2):
            status = gr.Markdown()
            fields = gr.JSON(label="Extracted fields")
    xml_view = gr.Code(label="XRechnung XML (UBL)")
    xml_download = gr.File(label="Download XML")

    button.click(run, inputs=pdf, outputs=[status, fields, xml_view, xml_download])

if __name__ == "__main__":
    demo.launch()