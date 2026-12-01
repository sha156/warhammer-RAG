# Docker restart durability and recovery

This covers the local Docker Desktop host that runs `rag-api-1` (127.0.0.1:8000) and
`rag-web-1` (127.0.0.1:3001 on this host). Both services in `docker-compose.yml` use
`restart: unless-stopped`, so they come back on their own whenever the engine starts.
What has failed before is the engine itself.

**Web port.** `docker-compose.yml` publishes the web service on 127.0.0.1:3000, but the
Soccer HOT web container (`soccer-hot-web-1`) binds the same port. On this host the web
service is therefore started with a compose override that replaces its port mapping with
`127.0.0.1:3001:3000` (`ports: !override`). The API's `WEB_API_CORS` allows both 3000 and
3001. The override is not in the repository; if you recreate the web container without it,
it will try 3000 and collide with Soccer HOT.

## What is configured

- Docker Desktop **start on login** is on: `"AutoStart": true` in
  `%APPDATA%\Docker\settings-store.json`. It was off until 2026-11-28, which is why
  Docker didn't come up after the Oct 29 reboot. Change this setting only while Docker
  Desktop is stopped, or from Settings → General, because Desktop rewrites the file
  when it exits.
- There is also a Windows Run entry for Docker Desktop (`HKCU\...\Run`). Its
  `StartupApproved` value is twelve zero bytes, so whether Windows treats it as enabled is
  not established. After the 2026-11-30 reboot, Docker Desktop started at 15:59:15 local
  time with `--reason=open-tray`, 13 s after logon, but nothing recorded shows whether
  `AutoStart` or the Run entry launched it.

## Health check

```bash
timeout 20 docker version --format '{{.Server.Version}}'   # engine answers?
docker ps --format '{{.Names}} | {{.Status}}'              # rag-api-1 healthy, rag-web-1 up
curl --noproxy '*' -s http://127.0.0.1:8000/healthz        # "ok":true,"ready":true
curl --noproxy '*' -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:3001/   # 200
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

## Restart verification (F7.3, 2026-11-30)

The machine rebooted without a planned shutdown at 15:58 local time on 2026-11-30
(Kernel-Power 41 and 6008, no 1074; the cause is not known). Nobody restarted Docker by
hand afterwards:

- Logon at 15:59:02, `com.docker.backend` at 15:59:13, Docker Desktop at 15:59:15.
- `rag-api-1` and `rag-web-1` started at 15:59:26 with zero restarts. The API's
  preflight found all five assets, `/healthz` answered 200 at 15:59:31, and warmup
  finished at 15:59:44.
- The health check above passed seven hours later (web 200 on 3001).

Not established: whether the logon itself was automatic (`AutoAdminLogon` and
`DisableAutomaticRestartSignOn` are unset), which mechanism launched Docker Desktop, and
how the 2026-11-29 boot recovered. Evidence:
`db_sources/release-check-20260930/host/finish/F7/F7.3-20261130/`.

Don't reboot just to repeat this check. A Docker Desktop restart, like the 2026-11-28
recovery, is not a reboot and does not count.
