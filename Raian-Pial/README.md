# CSC-SP1-Group-6
Senior Project I Peer Review Group 6

Members:
- Kapil Tamang
- Raian Pial
- Hirwa Divin Iradukunda

Instructor:
Kurt Brown

## Raian Pial — Week 6 load balancing prototype

Use Python 3.12 with its standard library, Git, and a terminal in the Raian-Pial folder containing this README. The examples bind only to the loopback interface and choose a free port. The coordinator runs in the driver process and four child processes act as workers.

```sh
python3 demo.py check
python3 demo.py benchmark
python3 admission_check.py
```

On Windows use `py -3.12` in place of `python3`. The check prints JSON records for T1 (normal execution), T3 (lost reply and duplicate), T2 (last slot), T4 (worker transfer and retention), invalid input and malformed completion. The admission script repeats its separate last-slot fixture 100 times. The benchmark prints one environment record and four trial records. Each trial includes individual request times, coordinator events and totals. To save a new run, redirect output to a fresh filename, e.g. `python3 demo.py benchmark > benchmark-new.jsonl`. Commands exit automatically after stopping workers and closing the server. A new invocation starts an empty run.

The distributed path uses real HTTP calls, a coordinator lock and worker processes. Synthetic integers stand in for user data. The adverse test deliberately closes one response connection. Run evidence is exported by the driver. Live coordinator state lasts for one run. Do not expose the trusted worker endpoints outside localhost.

The [design](DESIGN.md) links the recorded results and limitations. The [GitHub Actions workflow](../.github/workflows/week5.yml) runs the integration checks and the earlier admission check on pushes to main and pull requests targeting main. The [Week 6 clean-checkout CI log](evidence/week6-ci.txt) identifies the tested source revision.

## Raian Pial — Final Submission

The final prototype includes a browser-based interface for demonstrating admission control, request routing, dynamic worker allocation, duplicate request protection, and concurrent request handling.

### Running the final prototype

Requires Python 3.10 or later. No additional Python packages are required.

From the repository's root directory, enter the Raian-Pial folder:

```sh
cd Raian-Pial
```

Then run:

```sh
python3 finals/src/demo.py
```

On Windows, run:

```powershell
py finals/src/demo.py
```

The dashboard will automatically open in your browser. If it does not open automatically, use the local URL displayed in the terminal.

Press Ctrl+C in the terminal to stop the application.

### Final submission files

- [Final prototype source code](finals/src/)
- [Final demonstration video](finals/video/Raian%20Pial%20Final%20Demo%20Video.mp4)
- [Design document](DESIGN.md)

The demonstration video can be downloaded directly from GitHub.
