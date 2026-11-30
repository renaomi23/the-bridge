# The Bridge

A news site that tracks new research from top economics journals, working-paper series and leading science, math and operations-research journals, and explains the most interesting papers in plain English.

## How it works

Every 4 hours, GitHub runs `pipeline/run.py`, which does three things:

1. **Collect** (`pipeline/collect.py`): checks every source in `config/sources.json` and adds new papers to `data/store.json`. This step is free.
2. **Choose and write** (`pipeline/editor.py`): once a day, ranks new papers against `config/interests.json`. Claude then picks the Flagship Paper of the Day plus a few featured papers, and writes each one up (findings, methodology, implications, caveats). Without an API key, the top-ranked papers are shown with their abstracts instead.
3. **Publish** (`pipeline/publish.py`): writes the small data files in `data/site/` that the web pages read.

## Things you can edit

| File | What it does |
|---|---|
| `picks.txt` | Add your own papers (a DOI or link per line, optionally followed by `flagship`). |
| `config/interests.json` | Your reader profile and topic keywords, which steer what gets featured. |
| `config/sources.json` | Which journals and feeds are tracked. |
| `pipeline/editor.py` (top) | Which Claude models are used. |
| `assets/bridge.css` | Colors, fonts and layout. |

## Running it yourself

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...   # optional
python pipeline/run.py
```

Then open `index.html` in a browser.
