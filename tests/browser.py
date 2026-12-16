"""Browser smoke test on an isolated, self-hosted, temporary workspace."""

import json
import os
import socket
import tempfile
import threading
import time
from io import BytesIO
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright
from reportlab.pdfgen import canvas

from app.main import create_app
from tests.test_core import config


def verify(url):
    stream = BytesIO()
    pdf = canvas.Canvas(stream)
    pdf.drawString(50, 750, "Travel policy overview")
    pdf.showPage()
    pdf.drawString(50, 750, "A travel reimbursement requires an itemized receipt from the hotel.")
    pdf.save()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None)
        page = browser.new_page(viewport={"width": 1440, "height": 940})
        errors = []
        page.on("pageerror", lambda err: errors.append(err))
        page.set_default_timeout(7500)
        page.goto(url)
        page.wait_for_selector(".prompt")
        page.click("#rotate")
        assert "canary" in page.locator(".prompt").first.inner_text()
        page.click("#tune")
        page.select_option("#method", "dense")
        page.fill("#limit", "4")
        page.click("#settings .primary")
        assert page.inner_text("#modeName") == "Vector"
        page.select_option("#collection", "Engineering")
        page.locator(".prompt").first.click()
        page.wait_for_selector(".citation")
        assert len(page.query_selector_all(".sources summary")) == 4
        page.click("#trace")
        assert "Vector" in page.inner_text("#modalBody")
        page.click("#close")
        page.click("#reset")
        page.reload()
        page.locator(".prompt").first.click()
        page.locator(".citation").first.click()
        page.wait_for_timeout(500)
        page.click(".sourceContent .link")
        page.wait_for_selector("#modal[open]")
        assert "Missing settlement" in page.inner_text("#modalTitle")
        page.click("#close")
        page.click('[data-page="documents"]')
        page.wait_for_selector(".docrow")
        assert page.locator(".docrow").count() == 18
        page.click("#upload")
        page.select_option("#addForm select", "Policies")
        page.set_input_files(
            "input[type=file]",
            dict(name="travel.pdf", mimeType="application/pdf", buffer=stream.getvalue()),
        )
        page.click("#index")
        page.wait_for_selector("text=Document created")
        page.fill("#docSearch", "travel")
        assert page.locator(".docrow").count() == 1
        page.click(".docrow button")
        page.wait_for_selector("#modal[open]")
        assert "itemized receipt" in page.inner_text("#modalBody")
        page.click("#close")
        page.click("[data-page=ask]")
        page.select_option("#collection", "Policies")
        page.fill("#question", "What does a travel reimbursement require?")
        page.press("#question", "Enter")
        page.wait_for_selector(".citation")
        assert "itemized receipt" in page.inner_text(".answer")
        assert "p. 2" in page.locator(".sources summary").first.inner_text()
        page.click("[data-page=documents]")
        page.wait_for_selector("[data-remove]")
        page.locator("[data-remove]").first.click()
        page.click("#delete")
        page.wait_for_selector("text=Document removed")
        page.click("[data-page=evaluation]")
        page.wait_for_selector("table")
        page.click("#run")
        page.wait_for_selector("text=Benchmark complete", timeout=30000)
        with page.expect_download() as info:
            page.click("#download")
        assert json.load(open(info.value.path()))["questions"] == 24
        for viewport in [360, 390, 768, 1280]:
            page.set_viewport_size({"width": viewport, "height": 844})
            for view in ["ask", "documents", "evaluation"]:
                page.click(f'[data-page="{view}"]')
                page.wait_for_timeout(100)
                assert page.evaluate("document.body.scrollWidth <= window.innerWidth"), (
                    view,
                    viewport,
                )
        assert not errors, errors
        print("All browser scenarios passed")
        browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp, socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        api = create_app(config(data=Path(temp), seed=True))
        server = uvicorn.Server(uvicorn.Config(api, log_level="warning"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            for _ in range(1800):
                if server.started:
                    break
                if not worker.is_alive():
                    raise RuntimeError("Local test server failed.")
                time.sleep(0.1)
            if not server.started:
                raise TimeoutError("Start timed out. Run python -m app.models first.")
            verify(f"http://127.0.0.1:{port}")
        finally:
            server.should_exit = True
            worker.join(20)
