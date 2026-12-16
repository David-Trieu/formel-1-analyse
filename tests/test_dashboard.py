"""Klick-Tests im echten Browser: Jede Bedienung des Dashboards muss funktionieren."""
import functools, http.server, os, shutil, threading
import pytest
from playwright.sync_api import sync_playwright, expect

DOCS = os.path.join(os.path.dirname(__file__), "..", "docs")


@pytest.fixture(scope="session")
def url():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=DOCS)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}/"
    srv.shutdown()


@pytest.fixture()
def page(url):
    chrome = shutil.which("google-chrome") or shutil.which("chromium")
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        fehler = []
        pg.on("pageerror", lambda e: fehler.append(str(e)))
        pg.on("console", lambda m: m.type == "error" and fehler.append(m.text))
        pg.goto(url)
        expect(pg.locator("#kFahrer .kpi").first).to_be_visible()
        yield pg
        assert not fehler, f"JavaScript-Fehler: {fehler}"
        b.close()


def zeitraum(pg, von, bis):
    pg.select_option("#fVon", str(von))
    pg.select_option("#fBis", str(bis))


def test_fahrersuche_ersetzt_text_und_waehlt(page):
    inp = page.locator("#fSuche")
    inp.click()
    expect(page.locator("#fahrer .cb ul")).to_be_visible()
    inp.press_sequentially("verstap")
    page.locator("#fahrer .cb li", has_text="Max Verstappen").click()
    expect(inp).to_have_value("Max Verstappen")
    expect(page.locator("#fahrer .cb ul")).to_be_hidden()
    expect(page.locator("#fTeams")).to_contain_text("Red Bull")


def test_fahrersuche_mit_tastatur_und_escape(page):
    inp = page.locator("#fSuche")
    inp.click()
    inp.press_sequentially("alonso")
    inp.press("Enter")
    expect(inp).to_have_value("Fernando Alonso")
    inp.click()
    inp.press_sequentially("xyz")
    expect(page.locator("#fahrer .cb li.leer")).to_be_visible()
    inp.press("Escape")
    expect(inp).to_have_value("Fernando Alonso")
    expect(page.locator("#fahrer .cb ul")).to_be_hidden()


def test_klick_ausserhalb_schliesst_liste(page):
    page.locator("#fSuche").click()
    page.locator("#fahrer h2").click()
    expect(page.locator("#fahrer .cb ul")).to_be_hidden()


def test_zeitraum_zeigt_nur_aktive_fahrer(page):
    zeitraum(page, 1960, 1969)
    inp = page.locator("#fSuche")
    expect(inp).not_to_have_value("Lewis Hamilton")
    inp.click()
    namen = page.locator("#fahrer .cb li").all_inner_texts()
    assert namen and not any("Hamilton" in n for n in namen)
    inp.press_sequentially("hamilton")
    expect(page.locator("#fahrer .cb li.leer")).to_be_visible()
    inp.press("Escape")
    expect(page.locator("#kFahrer .kpi").nth(1)).not_to_contain_text("0\nRennen")


def test_zeitraum_filtert_teams_strecken_saisons(page):
    zeitraum(page, 2022, 2025)
    teams = page.locator("#tSel option").all_inner_texts()
    assert "Red Bull" in teams and "Brabham" not in teams
    strecken = page.locator("#sSel option").all_inner_texts()
    assert any("Las Vegas" in s for s in strecken) and not any(s.startswith("AVUS") for s in strecken)
    saisons = page.locator("#wSaison option").all_inner_texts()
    assert saisons == ["2025", "2024", "2023", "2022"]
    page.select_option("#fAera", label="Historisch (bis 2009)")
    expect(page.locator("#fBis")).to_have_value("2009")
    assert "Las Vegas" not in " ".join(page.locator("#sSel option").all_inner_texts())


def test_auswahlfelder_aendern_inhalt(page):
    page.select_option("#tSel", label="McLaren")
    expect(page.locator("#kTeam")).to_contain_text("Konstrukteurs-Titel")
    page.select_option("#wSaison", "2021")
    expect(page.locator("#wInfo")).to_contain_text("2021: Weltmeister Max Verstappen")
    page.click("#wT")
    expect(page.locator("#wT")).to_have_class("on")
    page.locator("#tWM a", has_text="2008").click()
    expect(page.locator("#wInfo")).to_contain_text("Lewis Hamilton")


def test_fahrervergleich(page):
    a = page.locator("#vA")
    a.click()
    a.press_sequentially("senna")
    page.locator("#vergleich .cb li", has_text="Ayrton Senna").click()
    b = page.locator("#vB")
    b.click()
    b.press_sequentially("prost")
    b.press("Enter")
    expect(page.locator("#tVgl")).to_contain_text("Alain Prost")
    expect(page.locator("#duell")).to_contain_text("McLaren")
