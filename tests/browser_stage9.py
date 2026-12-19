"""Local Chrome acceptance check for the upload-to-forecast workflow."""
import calendar
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from websockets.sync.client import connect


def verify(ws):
    serial = 0
    def command(method, **params):
        nonlocal serial
        serial += 1
        ws.send(json.dumps(dict(id=serial, method=method, params=params)))
        while True:
            event = json.loads(ws.recv(timeout=15))
            if event.get("id") == serial:
                return event["result"]

    def evaluate(script):
        result = command("Runtime.evaluate", expression=script, returnByValue=True)
        assert "exceptionDetails" not in result, result
        return result["result"].get("value")

    command("Network.enable")
    width = int(os.getenv("INSIGHTFORGE_TEST_WIDTH", "390"))
    command("Emulation.setDeviceMetricsOverride", width=width, height=844, deviceScaleFactor=1, mobile=width < 761)
    command("Network.setBlockedURLs", urls=["https://*"])
    command("Page.navigate", url="http://127.0.0.1:18761/")
    for _ in range(100):
        if evaluate("!!document.querySelector('input[name=username]')"):
            break
        time.sleep(.1)
    assert evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")
    assert evaluate("document.querySelector('meta[property=\"og:image\"]').content.endsWith('/static/preview.png')")
    command("Input.dispatchKeyEvent", type="keyDown", key="Tab", windowsVirtualKeyCode=9)
    command("Input.dispatchKeyEvent", type="keyUp", key="Tab", windowsVirtualKeyCode=9)
    assert evaluate("document.activeElement.matches(':focus-visible') && getComputedStyle(document.activeElement).outlineStyle !== 'none'")
    evaluate("(()=>{const f=document.querySelector('form[action=\"/account/register\"]'); f.closest('details').open=true; f.elements.username.value='browser-demo'; f.elements.password.value='temporary-test-password'; f.requestSubmit()})()")
    for _ in range(100):
        if evaluate("document.readyState==='complete' && !!document.querySelector('#upload-form')"):
            break
        time.sleep(.1)
    rows = ["Date,Region,Revenue"]
    for month in range(1, 13):
        end = calendar.monthrange(2025, month)[1]
        rows.extend([f"2025-{month:02}-01,East,{month*100}", f"2025-{month:02}-{end},West,{month*50}"])
    fixture = json.dumps("\n".join(rows))
    evaluate("(()=>{const d=new DataTransfer();d.items.add(new File([" + fixture + "],'demo.csv'));document.querySelector('#file-drop').dispatchEvent(new DragEvent('drop',{dataTransfer:d,bubbles:true,cancelable:true}));document.querySelector('#upload-button').click()})()")
    for _ in range(150):
        content = evaluate("document.querySelector('#insights-list').innerText")
        history = evaluate("document.querySelector('#history-list').innerText")
        if history and "Next-month revenue estimate" in content:
            break
        time.sleep(.1)
    for expected in ["Next-month revenue estimate", "1,950", "11,700", "East", "Monthly revenue comparison"]:
        assert expected in content, (expected, content)
    assert history
    evaluate("document.querySelector('#history-list button').click()")
    assert "Insights summary" in evaluate("document.querySelector('#saved-analysis-content').innerText")
    assert evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), "Horizontal page overflow"
    evaluate("document.querySelector('.workspace-main > details').open=true")
    assert evaluate("Array.from(document.querySelectorAll('button')).filter(b=>b.checkVisibility()).every(b=>getComputedStyle(b).whiteSpace==='nowrap' && b.scrollWidth<=b.clientWidth+1)")
    evaluate("document.querySelector('.workspace-main > details').open=false")
    for chart_type in ("comparison", "totals", "trend", "distribution"):
        evaluate(f"document.querySelector('#chart-type').value='{chart_type}';document.querySelector('#chart-type').dispatchEvent(new Event('change'));document.querySelector('#generate-chart-button').click()")
        selector = ".scatterlayer path" if chart_type == "trend" else ".barlayer path"
        for _ in range(100):
            if evaluate(f"!!document.querySelector('{selector}') && !document.querySelector('#generate-chart-button').disabled"):
                break
            time.sleep(.1)
        expected_type = {"comparison": "bar", "totals": "bar", "trend": "scatter", "distribution": "histogram"}[chart_type]
        assert evaluate("document.querySelector('.js-plotly-plot').data[0].type") == expected_type
    timing = command("Runtime.evaluate", awaitPromise=True, returnByValue=True, expression="""(async () => {
      const graph = document.querySelector('.js-plotly-plot');
      const times = [];
      for (let i = 0; i < 90; i++) {
        times.push(await new Promise(requestAnimationFrame));
        Plotly.Fx.hover(graph, [{curveNumber: 0, pointNumber: i % 2}]);
      }
      const gaps = times.slice(1).map((t,i)=>t-times[i]);
      return Math.round(10000 / Math.max(...gaps)) / 10;
    })()""")
    print(f"Chrome {width}px: keyboard focus, metadata, upload, saved results, four charts, no page overflow or wrapping buttons. Slowest sampled chart hover frame: {timing['result']['value']} FPS.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = dict(os.environ, PYTHONPATH=os.getcwd(), DATABASE_URL="sqlite:///"+str(Path(folder)/"test.db"), GEMINI_API_KEY="")
        server = subprocess.Popen([sys.executable, "-c", "from app.main import app; from app.database import Base,engine; Base.metadata.create_all(engine); import uvicorn; uvicorn.run(app,port=18761)"], env=env)
        chrome = Path(os.environ["ProgramFiles"])/"Google/Chrome/Application/chrome.exe"
        browser = subprocess.Popen([str(chrome), "--headless=new", "--disable-background-networking", "--remote-debugging-port=0", "--user-data-dir="+folder, "about:blank"])
        try:
            for _ in range(150):
                try:
                    urlopen("http://127.0.0.1:18761/health", timeout=.5).close()
                    port = (Path(folder)/"DevToolsActivePort").read_text().splitlines()[0]
                    targets = json.load(urlopen(f"http://127.0.0.1:{port}/json/list"))
                    break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Browser or server failed to start")
            with connect(next(t["webSocketDebuggerUrl"] for t in targets if t["type"]=="page")) as ws:
                verify(ws)
        finally:
            browser.terminate()
            server.terminate()
            browser.wait()
            server.wait()
