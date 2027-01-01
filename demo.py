"""Run a disposable private local authoring demo. Ctrl-C stops and removes state."""
import tempfile,threading
from pathlib import Path
from app import reset,serve
with tempfile.TemporaryDirectory(prefix="flowstudio-demo-") as temp:
    db=Path(temp)/"demo.sqlite";reset(db)
    with serve(db) as url:
        print("Open "+url+" in a browser. Local synthetic state; Ctrl-C to stop.",flush=True)
        try:threading.Event().wait()
        except KeyboardInterrupt:pass
