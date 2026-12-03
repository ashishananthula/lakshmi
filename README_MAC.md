# Lakshmi on macOS

This folder is the complete Lakshmi trading terminal, packaged to run on a Mac.

## What you need

- An Apple Silicon Mac (M1 or newer). Intel Macs are not supported by the pinned PyTorch version.
- Python 3.11 (`brew install python@3.11`, or the installer from python.org).
- About 3 GB of free disk space (mostly Python packages).

## Install (once)

1. Put all the `lakshmi_partNN.zip` files in one folder, for example Downloads.
2. Open Terminal in that folder and unzip every part into one `lakshmi` folder:

       for f in lakshmi_part*.zip; do unzip -qo "$f"; done

   Use Terminal for this. Double-clicking in Finder makes separate `lakshmi 2`, `lakshmi 3` folders instead of merging.
3. Go into the folder and run the setup:

       cd lakshmi
       bash setup_mac.sh

   If it says LightGBM could not load, run `brew install libomp` and run the script again.

## Run

    bash run_mac.sh          # teal-black look, http://localhost:8611
    bash run_mac.sh blue     # blue-white look, http://localhost:8610

The browser opens by itself. Stop the app with Ctrl+C.

## Sample data in this copy

- Daily prices are complete: all 495 NIFTY 500 stocks, Oct 2021 to Oct 2026.
- 1-minute prices are a **sample**: the last 30 sessions (29 Sep to 29 Oct 2026) for all 495 stocks. Intraday charts
  and paper orders work for those sessions; older intraday history is not included.
- To add the full 5-year 1-minute history later, put the full files into
  `source_data/data/historical/fyers/nifty500_full/2021-10-29_to_2026-10-29/three_years/1` (replacing the sample
  files) and the recent files into `.../last_30_days/1`, then delete the file `source_data/SAMPLE_DATA`.

## Good to know

- **Sign-in is on.** The first-run `admin` password is written to `~/AstraQuant/secrets/initial_admin.txt`.
  To skip the sign-in page (local use only), start it with `ASTRA_NO_LOGIN=1 bash run_mac.sh`.
- **Fresh account.** The Mac starts with a new, empty paper account. Orders, watchlists and settings from the
  Windows machine are not included.
- **Where things live.** Code is in this folder. The app's own database and backups are in `~/AstraQuant`.
  Price data is in `source_data` and is only read, never changed.
- **Tests:** `./.venv/bin/python -m pytest tests -q`. With the sample data a few tests that expect the full
  5-year 1-minute history will fail; that is expected.

This package was built and tested on Windows. The macOS setup script has not been run on a Mac yet, so treat the
first run as the test: if `setup_mac.sh` stops with an error, the message says what to do.
