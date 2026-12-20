# Two-PC Relay / Handoff Training Guide (HolobotNet-v2)

This setup lets you train `HolobotNet-v2` on **one PC at a time** (e.g., PC1 by day, PC2 overnight) while keeping your **code, Unity assets, exported `.npz` model, training checkpoints, PFSP league opponents, and validation history** 100% aligned without bloating Git.

## What goes where

| Data | Synced via | Why |
|---|---|---|
| Code, Unity `Assets/`, `decks/`, docs, `ppo_v2_latest.npz` (2 MB), `Simulator/relay_status.json` | **Git** (`Git_AutoSync.cmd`, `Relay_Push.cmd`, `Relay_Pull.cmd`) | Small (~50 MB repo), versioned, diffable. `relay_status.json` acts as the authoritative relay baton (`matches`, `sha256`, `hostname`). |
| `Simulator/runs/league_v2/latest.pt` (7.3 MB), incremental `league/league_*.pt`, `validation_*.json` | **Shared Folder** (OneDrive / Google Drive / Syncthing / LAN share / USB) via `Relay_Push.cmd` & `Relay_Pull.cmd` | Keeps binary `.pt` checkpoints out of Git history while transferring only newly created `league_*.pt` files incrementally. |
| `Simulator/runs/league_v2/match_*.pt` | **Local only** | Historical per-eval snapshots (~1 GB+) are not needed to resume training on the other PC. |
| `Simulator/.venv-rl/` | **Local only** | Recreated automatically on PC2 the first time you run `Train_League_V2.cmd`. |

---

## One-time setup

### 1. Connect this repo to GitHub (or GitLab / Gitea) on PC1
Create an empty private repository on GitHub (do **not** add a README or `.gitignore`), then run from `Holobot_Unity_Start01`:

```powershell
git remote add origin https://github.com/<your-user>/<your-repo>.git
git push -u origin main
```

### 2. Choose a shared relay folder (OneDrive, Google Drive, Syncthing, NAS, or USB)
Create an empty folder synced between both PCs, for example:
- `C:\Users\<you>\OneDrive\Holobot_Relay`
- or a Syncthing folder shared between PC1 and PC2.

Configure PC1 (saved to gitignored `relay_config.local.json`):

```bat
Simulator\.venv-rl\Scripts\python.exe Simulator\rl_v2\relay_sync.py init-config --sync-dir "C:\Users\<you>\OneDrive\Holobot_Relay" --workers 6
```

*(If you skip this step, `Relay_Push.cmd` and `Relay_Pull.cmd` will prompt you interactively the first time.)*

### 3. Set up PC2
1. Clone your repo on PC2:
   ```powershell
   git clone https://github.com/<your-user>/<your-repo>.git
   cd <your-repo>
   ```
2. Run `Relay_Pull.cmd` (it will ask for PC2's local path to the same shared relay folder and PC2's preferred CPU worker count).
3. Start training with `Train_League_V2.cmd 600000` — on first run, it automatically creates `Simulator\.venv-rl` and installs `Simulator\rl_v2\requirements.txt` (including PyTorch).

---

## Daily Relay / Handoff Workflow

### When stopping training on PC1 (Handing off OUT)
1. Stop `Train_League_V2.cmd` (`Ctrl+C` or let the target match count finish).
2. Run:
   ```bat
   Relay_Push.cmd
   ```
   This verifies training is stopped, copies `latest.pt` + any new `league_*.pt` + `validation_*.json` to your shared folder, writes SHA256 checksums, updates `Simulator/relay_status.json`, and commits + pushes Git.
3. Wait until OneDrive / Google Drive / Syncthing finishes uploading the relay folder.

### When starting training on PC2 (Receiving handoff IN)
1. Run:
   ```bat
   Relay_Pull.cmd
   ```
   This pulls latest Git code first, verifies the shared folder isn't behind Git's `relay_status.json`, verifies the SHA256 checksum of `latest.pt`, and atomically imports `latest.pt` + new `league_*.pt` + `validation_*.json`.
2. Run:
   ```bat
   Train_League_V2.cmd <new_target_matches>
   ```
   `Train_League_V2.cmd` also checks `relay_status.json` automatically before starting so you can never accidentally resume from a stale checkpoint.

---

## Extra Commands

- **Auto-sync code/assets only (no checkpoint transfer):**
  ```bat
  Git_AutoSync.cmd "Updated card effects"
  ```
- **Check alignment status across Local, Git, and Shared Folder:**
  ```bat
  Simulator\.venv-rl\Scripts\python.exe Simulator\rl_v2\relay_sync.py status
  ```
- **Offline USB transfer (no cloud folder needed):**
  ```bat
  :: On PC1 (packs latest.pt + 16 evenly spaced league checkpoints + validations)
  Simulator\.venv-rl\Scripts\python.exe Simulator\rl_v2\relay_sync.py pack E:\handoff.zip --max-league 16

  :: On PC2
  Tools\Python\python.exe Simulator\rl_v2\relay_sync.py unpack E:\handoff.zip
  ```
