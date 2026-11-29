# Docker restart durability and recovery

This covers the local Docker Desktop host that runs `rag-api-1` (127.0.0.1:8000) and
`rag-web-1` (127.0.0.1:3100). Both services in `docker-compose.yml` use
`restart: unless-stopped`, so they come back on their own whenever the engine starts.
What has failed before is the engine itself.

## What is configured

- Docker Desktop **start on login** is on: `"AutoStart": true` in
  `%APPDATA%\Docker\settings-store.json`. It was off until 2026-11-28, which is why
  Docker didn't come up after the Oct 29 reboot. Change this setting only while Docker
  Desktop is stopped, or from Settings → General, because Desktop rewrites the file
  when it exits.
- There is also a Windows Run entry for Docker Desktop (`HKCU\...\Run`). Whether it fires
  is unproven: the processes running on Nov 28 had started at 04:10, about 17 hours after
  the Nov 27 11:05 boot, and nobody knows whether that was the first start.

## Health check

```bash
timeout 20 docker version --format '{{.Server.Version}}'   # engine answers?
docker ps --format '{{.Names}} | {{.Status}}'              # rag-api-1 healthy, rag-web-1 up
curl --noproxy '*' -s http://127.0.0.1:8000/healthz        # "ok":true,"ready":true
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3100/   # 200
```

Always wrap the Docker CLI in `timeout`. A hung backend makes `docker` wait forever.

## Failure 1: engine hangs while containers keep running (seen 2026-11-28)

**Symptoms.**
- `docker version`, `docker ps`, `docker desktop status` and `docker desktop stop`
  all hang.
- The API on :8000 still answers `/healthz`.
- `%LOCALAPPDATA%\Docker\log\vm\init.log` repeats every ~5.5 minutes:
  `backend /time request timed out: Get "http://ipc/time": context deadline exceeded`
  (on 2026-11-28 it began at 17:13Z).

**Recovery.** This needs no data reset.

1. Save evidence first: copy `log\vm\init.log`, the tail of
   `log\host\com.docker.backend.exe.log` and `settings-store.json`.
2. Force-stop Docker Desktop:
   ```powershell
   Get-Process "Docker Desktop","com.docker.backend","com.docker.build" -ErrorAction SilentlyContinue | Stop-Process -Force
   wsl.exe --terminate docker-desktop
   ```
3. Start it again: `"C:\Program Files\Docker\Docker\Docker Desktop.exe"`.
4. Run the health check.

On 2026-11-28 the engine answered about 20 s after the start, and every
`unless-stopped` container came back. The Soccer HOT worker crash-looped once with
Postgres `57P03` ("database is starting up") until its DB turned healthy. That is
expected and recovers by itself.

The cause of the hang is not known.

## Failure 2: Desktop won't start because of stale Unix sockets (seen 2026-09-16 and 2026-09-18)

**Symptom.** Startup fails with:
- `initializing Inference manager: listening on unix://...\AppData\Local\Docker\run\dockerInference: remove ...: The file cannot be accessed`
- or the same error for `...\AppData\Local\docker-secrets-engine\engine.sock`.

**Recovery.** Full record: error-notes
`common/20260916-error-01-docker-stale-unix-sockets.md`.

1. Stop every Docker Desktop and backend process. `docker desktop stop` can claim
   Desktop isn't running while crashed processes still exist, so check with
   `Get-Process`.
2. Check the exact absolute paths. Then rename both parent directories to siblings with
   a timestamp suffix, and recreate them empty:
   - `%LOCALAPPDATA%\Docker\run` → `run.stale-<yyyymmdd-hhmmss>`
   - `%LOCALAPPDATA%\docker-secrets-engine` → `docker-secrets-engine.stale-<...>`

   Rename, don't delete: the socket files can't be accessed, and the backups are the
   evidence. Fixing only `run` moves the failure on to the Secrets Engine listener.
3. Start Docker Desktop and run the health check.

Disabling `EnableDockerAI` did **not** prevent a recurrence (2026-09-18). Treat it as
unproven. Never reset volumes, images or WSL distributions for either failure.

## Still to verify

Tasks 1 and 2 of plan item F7 are done. Task 3 is not: after the next **natural**
reboot, check that Docker Desktop starts on login and that the health check passes
without anyone touching it. Don't reboot just to produce that result. A Docker Desktop
restart, like the 2026-11-28 recovery, is not a reboot and does not count.
