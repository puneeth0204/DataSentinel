# DataSentinel

Compare an incoming batch with a trusted CSV before using it in a report. The dashboard separates individual record failures from batch-level changes, proposes checks and keeps the last five scan summaries visible.

### A reproducible incident

The included synthetic shop processed 80 incoming orders. **Four rows** need review. The batch also introduced a new channel field and the median order amount moved from 101 to 126.5.

| Check | Record number | What to investigate |
|---|---:|---|
| Outlier | 3 | Amount of 900 against a baseline concentrated around 101 |
| Blank | 7 | Missing region |
| Type mismatch | 9 | A word in the numeric units field |
| Duplicate | 16 | Replay of a previous order |

Record numbering starts at one after the header. Flagged records are counted once even if multiple checks fail. A batch alert does not increase that count.

### How it works

1. Parse headers, trim whitespace, compare column names and detect duplicate rows.
2. Infer numeric fields from nonblank baseline values. Skip names ending in id or code for these checks.
3. Use median absolute deviation (MAD) to flag values with absolute modified z-score above 3.5. Flag a median shift greater than twice the baseline MAD. Require five reference values and five current values for drift. A zero MAD skips statistical checks.
4. Group failures, display up to six record numbers per check and store only counts and UTC timestamps in SQLite.
5. Optionally ask a local model for a hypothesis based on aggregate counts and alert text. Validate the advice manually before changing data.

Thresholds are heuristics. Check them against labelled examples before operational use. A legitimate promotion can shift prices. No data is repaired automatically.

## Run on Windows with VS Code

1. Install [Python 3.12](https://www.python.org/downloads/windows/) with the Windows Python launcher. [VS Code](https://code.visualstudio.com/) is optional.
2. On [this repository](https://github.com/puneeth0204/DataSentinel), select **Code → Download ZIP**. In File Explorer right-click the ZIP and choose **Extract All**. Open the extracted folder containing `app.py`. Do not run from the compressed view.
3. Double-click `run_windows.bat` to run the tests and start the server. Alternatively open **VS Code → File → Open Folder** on that same folder. Select **Terminal → New Terminal** and run each line separately in PowerShell.

```powershell
py -3.12 --version
py -3.12 -m unittest -v
py -3.12 app.py
```

4. Wait for `OK` after 9 tests. The HTTP 400 line is the intentional malformed request test. Keep the terminal open after launching the app.
5. Open [http://127.0.0.1:8765](http://127.0.0.1:8765) in Chrome or Edge. The demo runs automatically. Use Ctrl+C in the terminal to stop the server. No pip install, account, database setup or API key is required.

### Git clone alternative

Run these lines in a PowerShell terminal in a parent folder where you want the project. This route requires [Git](https://git-scm.com/downloads).

```powershell
git clone https://github.com/puneeth0204/DataSentinel.git
cd DataSentinel
py -3.12 -m unittest -v
py -3.12 app.py
```

On macOS or Linux, use Python 3.12 and replace `py -3.12` with `python3`.

## Walk through the dashboard

1. Check for **80 records, 4 flagged rows, 4 issues and 2 alerts**.
2. Select `samples/baseline.csv` in both file pickers and click **Run scan**. Expect zero flagged rows.
3. Keep the same reference and choose `samples/batch.csv` as the input. Run again and inspect the history.
4. For your own data use a trusted historical CSV and a fresh export from the same process. Choose both before running. Input files stay unchanged.
5. The history combines all scan counts, including sample runs on page load, in `scans.sqlite3` in the working directory. Keep it private. Move it aside with the app stopped to start a fresh history.

**Load demo** resets the controls. **Download JSON** saves the report. **Print / Save PDF** opens the browser print dialog. Select Save as PDF for a shareable view of the displayed results. Review any private fields before sharing.

## Optional local AI

Install [Ollama](https://ollama.com/download) and start the desktop application. Choose a model your computer can run. For example, with an internet connection for the initial model download, stop the Python server and run in PowerShell from the project folder:

```powershell
ollama pull qwen2.5:3b
$env:LOCAL_MODEL = "qwen2.5:3b"
py -3.12 app.py
```

Open the dashboard, enable **Use local Ollama model**, then click **Run scan**. The local endpoint receives aggregate issue counts and alert text, including affected column names and drift statistics. Use a local model and nonsensitive data. Model availability and speed depend on your machine. If no model is configured, the request fails or the response is invalid, the app uses rules and labels the fallback. Tests simulate model responses. No live model is required for the demo.

## Code tour

| File | Responsibility |
|---|---|
| `app.py` | Local HTTP server, example loader and JSON endpoints |
| `common.py` | CSV validation, numeric parsing and optional model client |
| `engine.py` | Analysis workflow, checks and report construction |
| `dashboard.html` | Browser controls, charts, tables and downloads |
| `test_app.py` | Reproducible unit and HTTP tests |
| `samples/` | Synthetic CSV fixtures |

### Inspect the API

Keep the server running. Open another PowerShell terminal and run:

```powershell
$demo = Invoke-RestMethod http://127.0.0.1:8765/demo
$body = $demo | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/run -ContentType 'application/json' -Body $body | ConvertTo-Json -Depth 6
```

### Troubleshooting and scope

- If Windows cannot find `py`, check `python --version`. If it reports 3.12, replace `py -3.12` with `python`.
- If Python cannot open app.py, run `dir` and open the folder listing that file. If the port is busy, use `py -3.12 app.py --port 8865` and open the new address printed in the terminal.
- Use a comma-separated UTF-8 file with a unique header, at most 60 columns and 20,000 records per file. Keep the combined JSON request under 6 MB. No Excel workbook support. Export as CSV first.
- This is a local portfolio application for one user. Keep the server bound to loopback. It has no sign-in, hosted deployment or continuous processing. Share the repository URL with reviewers. Your local address only works on your machine.
