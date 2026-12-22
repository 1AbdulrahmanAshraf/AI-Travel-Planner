from pathlib import Path
from streamlit.testing.v1 import AppTest

def test_ui_demo():
    app=AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py",default_timeout=45).run()
    assert not app.exception
    next(b for b in app.button if b.label=="Generate itinerary").click().run(timeout=45)
    assert not app.exception
    assert not app.error
    assert any(m.label=="Remaining" and m.value=="130 EGP" for m in app.metric)

def test_provider_switcher(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY",raising=False)
    monkeypatch.delenv("GROQ_API_KEY",raising=False)
    app=AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py",default_timeout=45).run()
    app.radio[0].set_value("Live LLM").run()
    selection=next(s for s in app.selectbox if s.label=="LLM Provider")
    assert selection.value=="Gemini"
    assert any("GOOGLE_API_KEY" in x.value for x in app.warning)
    selection.set_value("Groq").run()
    assert not app.exception
    assert any("GROQ_API_KEY" in x.value for x in app.warning)
