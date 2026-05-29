import os
import sys
import types


def test_llm_summarizer_uses_chat(monkeypatch):
    from agents.services.task_runner import llm_summarizer

    monkeypatch.setattr(llm_summarizer, 'chat', lambda prompt, system='', agent_name='Rafiq', stream_to_console=False, **kwargs: 'LLM summary OK')
    out = llm_summarizer.summarize_with_llm('Some attachment text')
    assert out == 'LLM summary OK'


def test_llm_summarizer_falls_back(monkeypatch):
    from agents.services.task_runner import llm_summarizer

    def boom(*args, **kwargs):
        raise RuntimeError('no model')

    monkeypatch.setattr(llm_summarizer, 'chat', boom)
    text = 'Fallback text ' * 100
    out = llm_summarizer.summarize_with_llm(text)
    assert out.startswith('Fallback text')


def test_deepdoc_ocr_used_for_image(monkeypatch, tmp_path):
    from agents.services.task_runner import file_parsers

    img_path = tmp_path / 'sample.png'
    img_path.write_bytes(b'not-a-real-image')

    fake_mod = types.ModuleType('agents.file_agent.tools.libs.deepdoc.vision')

    class FakeOCR:
        def __init__(self, *args, **kwargs):
            pass

        def __call__(self, img, device_id=0, cls=True):
            return [((0, 0, 1, 1), ('DeepDoc OCR text', 0.99))]

    def fake_imdecode(*args, **kwargs):
        import numpy as np
        return np.zeros((10, 10, 3), dtype=np.uint8)

    fake_mod.OCR = FakeOCR
    monkeypatch.setitem(sys.modules, 'agents.file_agent.tools.libs.deepdoc.vision', fake_mod)

    import cv2
    monkeypatch.setattr(cv2, 'imdecode', fake_imdecode)

    out = file_parsers.extract_text_from_file(str(img_path))
    assert 'DeepDoc OCR text' in out


def test_deepdoc_ocr_used_for_pdf(monkeypatch, tmp_path):
    from agents.services.task_runner import file_parsers

    pdf_path = tmp_path / 'sample.pdf'
    pdf_path.write_bytes(b'%PDF-1.4 fake')

    fake_mod = types.ModuleType('agents.file_agent.tools.libs.deepdoc.vision')

    class FakeOCR:
        def __init__(self, *args, **kwargs):
            pass

        def __call__(self, img, device_id=0, cls=True):
            return [((0, 0, 1, 1), ('PDF OCR text', 0.95))]

    def fake_init_in_out(args):
        import numpy as np
        return [np.zeros((10, 10, 3), dtype=np.uint8)], [os.path.join(args.output_dir, 'page1.jpg')]

    fake_mod.OCR = FakeOCR
    fake_mod.init_in_out = fake_init_in_out
    monkeypatch.setitem(sys.modules, 'agents.file_agent.tools.libs.deepdoc.vision', fake_mod)

    out = file_parsers.extract_text_from_file(str(pdf_path))
    assert 'PDF OCR text' in out
