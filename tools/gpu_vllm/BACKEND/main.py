from __future__ import annotations

import csv
import io
import json
import os
import re
import shlex
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import paramiko
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(BACKEND_DIR / ".env", override=False)
ROOT = BACKEND_DIR.parent
UI_DIR = ROOT / "UI"
REMOTE_DIR = '$HOME/.cache/gpu-vllm-manager'


class ConnectRequest(BaseModel):
    host: str = Field(min_length=1, max_length=253)
    port: int = Field(default=22, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=64)
    password: str | None = Field(default=None, max_length=2048)
    private_key: str | None = Field(default=None, max_length=20000)
    private_key_passphrase: str | None = Field(default=None, max_length=2048)

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        value = value.strip()
        if not value or re.fullmatch(r"[A-Za-z0-9_.:-]+", value) is None:
            raise ValueError("Host chỉ được chứa hostname hoặc địa chỉ IP")
        return value

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        value = value.strip()
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}", value) is None:
            raise ValueError("Username SSH không hợp lệ")
        return value

    @model_validator(mode="after")
    def validate_auth(self) -> ConnectRequest:
        has_password = bool(self.password)
        has_key = bool(self.private_key and self.private_key.strip())
        if has_password == has_key:
            raise ValueError("Nhập đúng một phương thức xác thực: password hoặc private key")
        if self.private_key_passphrase and not has_key:
            raise ValueError("Passphrase chỉ dùng khi nhập private key")
        return self


class ModelStartRequest(BaseModel):
    model: str = Field(default="Qwen/Qwen2.5-32B-Instruct-AWQ", min_length=1, max_length=200)
    gpu_ids: list[int] = Field(min_length=1, max_length=4)
    max_model_len: int = Field(default=4096, ge=1024, le=32768)
    gpu_memory_utilization: float = Field(default=0.9, gt=0.5, le=0.95)
    port: int = Field(default=8000, ge=1024, le=65535)
    tool_call_parser: str = Field(default="hermes", pattern=r"^(hermes|qwen3_xml|llama3_json|mistral)$")
    vllm_executable: str = Field(default_factory=lambda: os.getenv("GPU_VLLM_EXECUTABLE", "vllm"), min_length=1, max_length=300)

    @field_validator("model")
    @classmethod
    def validate_model(cls, value: str) -> str:
        value = value.strip()
        if value.startswith("-") or ".." in value or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", value) is None:
            raise ValueError("Nhập model ID dạng org/model, không nhập command hoặc tham số shell")
        return value
    @field_validator("vllm_executable")
    @classmethod
    def validate_vllm_executable(cls, value: str) -> str:
        value = value.strip()
        path_parts = value.split("/")
        if value.startswith("-") or ".." in path_parts or re.fullmatch(r"[A-Za-z0-9_./-]+", value) is None:
            raise ValueError("Dùng tên lệnh hoặc đường dẫn tuyệt đối tới executable vLLM; không nhập tham số shell")
        return value

    @field_validator("gpu_ids")
    @classmethod
    def validate_gpu_ids(cls, value: list[int]) -> list[int]:
        if any(gpu_id < 0 for gpu_id in value) or len(set(value)) != len(value):
            raise ValueError("GPU IDs phải không âm và không trùng nhau")
        return value


class StopProcessRequest(BaseModel):
    force: bool = False


class RemoteManager:
    def __init__(self) -> None:
        self._client: paramiko.SSHClient | None = None
        self._host: str | None = None
        self._port: int | None = None
        self._username: str | None = None
        self._auth_method: str | None = None
        self._lock = threading.RLock()

    def connect(self, request: ConnectRequest) -> dict[str, str | int]:
        key = self._load_private_key(request.private_key, request.private_key_passphrase) if request.private_key else None
        candidate = paramiko.SSHClient()
        candidate.load_system_host_keys()
        candidate.set_missing_host_key_policy(paramiko.RejectPolicy())
        try:
            candidate.connect(
                hostname=request.host,
                port=request.port,
                username=request.username,
                password=request.password,
                pkey=key,
                allow_agent=False,
                look_for_keys=False,
                timeout=12,
                banner_timeout=12,
                auth_timeout=12,
            )
            with self._lock:
                self._close_locked()
                self._client = candidate
                self._host = request.host
                self._port = request.port
                self._username = request.username
                self._auth_method = "private key" if key else "password"
            self.start_setup()
            return self.session()
        except Exception as exc:
            candidate.close()
            if isinstance(exc, paramiko.BadHostKeyException):
                detail = "SSH host key không khớp known_hosts; kiểm tra fingerprint trước khi kết nối."
            elif isinstance(exc, paramiko.SSHException) and "not found in known_hosts" in str(exc):
                detail = "Host chưa có trong known_hosts. Hãy xác minh fingerprint rồi kết nối SSH lần đầu từ máy này."
            else:
                detail = "Không kết nối được SSH. Kiểm tra host, port, username, phương thức xác thực và quyền truy cập."
            raise HTTPException(status_code=502, detail=detail) from None

    def start_setup(self) -> None:
        script = (
            '#!/bin/sh\nset -eu\n'
            f'root="{REMOTE_DIR}"\n'
            'while [ -f "$root/vllm.pid" ] && kill -0 "$(cat "$root/vllm.pid")" 2>/dev/null '
            '&& [ ! -x "$root/venv/bin/vllm" ]; do sleep 10; done\n'
            'if command -v vllm >/dev/null 2>&1 || [ -x "$root/venv/bin/vllm" ]; then exit 0; fi\n'
            'echo "Đang tạo virtualenv và cài vLLM."\n'
            'python3 -m venv --without-pip "$root/venv"\n'
            'if ! "$root/venv/bin/python" -m pip --version >/dev/null 2>&1; then\n'
            '  "$root/venv/bin/python" -c "import urllib.request; urllib.request.urlretrieve(\'https://bootstrap.pypa.io/get-pip.py\', \'$root/get-pip.py\')"\n'
            '  "$root/venv/bin/python" "$root/get-pip.py"\n'
            '  rm -f "$root/get-pip.py"\n'
            'fi\n'
            '"$root/venv/bin/python" -m pip install vllm\n'
        )
        command = "\n".join([
            f'root="{REMOTE_DIR}"',
            'mkdir -p "$root"',
            'if command -v vllm >/dev/null 2>&1 || [ -x "$root/venv/bin/vllm" ]; then exit 0; fi',
            'if [ -f "$root/setup.pid" ] && kill -0 "$(cat "$root/setup.pid")" 2>/dev/null; then exit 0; fi',
            f'printf %s {shlex.quote(script)} > "$root/setup-vllm.sh"',
            'chmod 700 "$root/setup-vllm.sh"',
            'nohup "$root/setup-vllm.sh" > "$root/setup.log" 2>&1 < /dev/null &',
            'printf "%s\\n" "$!" > "$root/setup.pid"',
        ])
        code, _, err = self.run(command, timeout=15)
        if code:
            raise HTTPException(status_code=502, detail=f"Không thể bắt đầu thiết lập vLLM: {err.strip()[:300]}")

    def setup_status(self) -> dict[str, str]:
        command = "\n".join([
            f'root="{REMOTE_DIR}"',
            'if command -v vllm >/dev/null 2>&1 || [ -x "$root/venv/bin/vllm" ]; then echo ready; '
            'elif [ -f "$root/setup.pid" ] && kill -0 "$(cat "$root/setup.pid")" 2>/dev/null; then echo installing; '
            'else echo failed; fi',
            'tail -n 30 "$root/setup.log" 2>/dev/null || true',
        ])
        code, out, _ = self.run(command, timeout=15)
        if code:
            raise HTTPException(status_code=502, detail="Không đọc được trạng thái thiết lập vLLM")
        state, _, log = out.partition("\n")
        return {"state": state, "log": log}

    @staticmethod
    def _load_private_key(content: str | None, passphrase: str | None) -> paramiko.PKey:
        if not content:
            raise HTTPException(status_code=422, detail="Private key đang trống")
        candidates = (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey)
        for key_type in candidates:
            try:
                return key_type.from_private_key(io.StringIO(content), password=passphrase or None)
            except (paramiko.SSHException, ValueError, TypeError):
                continue
        raise HTTPException(status_code=422, detail="Không đọc được private key; kiểm tra định dạng và passphrase")

    def session(self) -> dict[str, Any]:
        with self._lock:
            active = self._client is not None and self._client.get_transport() is not None
            if active:
                active = bool(self._client.get_transport().is_active())
            return {
                "connected": active,
                "host": self._host if active else None,
                "port": self._port if active else None,
                "username": self._username if active else None,
                "auth_method": self._auth_method if active else None,
            }

    def disconnect(self) -> dict[str, bool]:
        with self._lock:
            self._close_locked()
        return {"connected": False}

    def _close_locked(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None
        self._host = None
        self._port = None
        self._username = None
        self._auth_method = None

    def run(self, command: str, timeout: int = 20) -> tuple[int, str, str]:
        with self._lock:
            if self._client is None or self._client.get_transport() is None or not self._client.get_transport().is_active():
                self._close_locked()
                raise HTTPException(status_code=409, detail="Chưa kết nối SSH")
            try:
                _, stdout, stderr = self._client.exec_command(command, timeout=timeout)
                out = stdout.read().decode("utf-8", errors="replace")
                err = stderr.read().decode("utf-8", errors="replace")
                code = stdout.channel.recv_exit_status()
                return code, out, err
            except (OSError, paramiko.SSHException) as exc:
                self._close_locked()
                raise HTTPException(status_code=502, detail="Kết nối SSH bị gián đoạn") from exc

    def gpu_inventory(self) -> list[dict[str, Any]]:
        command = (
            "nvidia-smi --query-gpu=index,name,memory.total,memory.used,utilization.gpu,"
            "temperature.gpu,power.draw --format=csv,noheader,nounits"
        )
        code, out, err = self.run(command, timeout=15)
        if code != 0:
            raise HTTPException(status_code=502, detail=f"Không đọc được nvidia-smi: {err.strip()[:300]}")
        rows: list[dict[str, Any]] = []
        for row in csv.reader(io.StringIO(out), skipinitialspace=True):
            if len(row) != 7:
                continue
            try:
                index, name, total, used, utilization, temperature, power = [part.strip() for part in row]
                total_mib = int(total)
                used_mib = int(used)
            except ValueError:
                continue
            rows.append(
                {
                    "index": int(index),
                    "name": name,
                    "memory_total_mib": total_mib,
                    "memory_used_mib": used_mib,
                    "memory_free_mib": max(total_mib - used_mib, 0),
                    "utilization_pct": _optional_number(utilization),
                    "temperature_c": _optional_number(temperature),
                    "power_w": _optional_number(power),
                }
            )
        if not rows:
            raise HTTPException(status_code=502, detail="nvidia-smi không trả về GPU; kiểm tra NVIDIA driver trên máy đích")
        return rows

    def gpu_processes(self) -> list[dict[str, Any]]:
        current_user = self.session()["username"]
        grouped: dict[int, dict[str, Any]] = {}
        for gpu in self.gpu_inventory():
            gpu_id = int(gpu["index"])
            command = (
                f"nvidia-smi -i {gpu_id} --query-compute-apps=pid,process_name,used_memory "
                "--format=csv,noheader,nounits"
            )
            code, out, err = self.run(command, timeout=15)
            if code != 0:
                raise HTTPException(status_code=502, detail=f"Không đọc được process GPU {gpu_id}: {err.strip()[:250]}")
            for row in parse_compute_app_rows(out, gpu_id):
                pid = row["pid"]
                process = grouped.get(pid)
                if process is None:
                    process = {
                        **row,
                        "gpu_ids": [gpu_id],
                        "owner": None,
                        "parent_pid": None,
                        "elapsed": None,
                        "state": None,
                        "command": row["process_name"],
                    }
                    grouped[pid] = process
                else:
                    if gpu_id not in process["gpu_ids"]:
                        process["gpu_ids"].append(gpu_id)
                    if row["used_memory_mib"] is not None:
                        previous = process["used_memory_mib"] or 0
                        process["used_memory_mib"] = previous + row["used_memory_mib"]

        code, sample, _ = self.run("nvidia-smi pmon -c 1 -s u", timeout=15)
        utilization = parse_gpu_process_utilization(sample) if code == 0 else {}

        for pid, process in grouped.items():
            code, out, _ = self.run(f"ps -p {pid} -o user=,ppid=,etime=,stat=,pcpu=,rss=,comm=", timeout=10)
            parts = out.strip().split(maxsplit=6) if code == 0 else []
            if len(parts) == 7:
                owner, parent_pid, elapsed, state, cpu, rss, command = parts
                process.update(
                    owner=owner,
                    parent_pid=int(parent_pid) if parent_pid.isdigit() else None,
                    elapsed=elapsed,
                    state=state,
                    cpu_percent=_optional_number(cpu),
                    rss_mib=round(int(rss) / 1024, 1) if rss.isdigit() else None,
                    command=command,
                )
            _, executable, _ = self.run(f"readlink /proc/{pid}/exe 2>/dev/null || true", timeout=10)
            process["executable"] = executable.strip() or None
            process["gpu_utilization"] = {str(gpu_id): utilization.get((gpu_id, pid)) for gpu_id in process["gpu_ids"]}
            process["can_stop"] = process_kill_allowed(process["owner"], current_user)
        return sorted(grouped.values(), key=lambda item: (item["gpu_ids"][0], item["pid"]))

    def gpu_process_command(self, pid: int) -> dict[str, str]:
        if pid <= 1:
            raise HTTPException(status_code=422, detail="PID không hợp lệ")
        if not any(process["pid"] == pid for process in self.gpu_processes()):
            raise HTTPException(status_code=404, detail="PID không còn là process đang dùng GPU")
        code, out, _ = self.run(f"ps -ww -p {pid} -o args=", timeout=10)
        if code != 0 or not out.strip():
            raise HTTPException(status_code=404, detail="Không đọc được command line hoặc process đã kết thúc")
        return {"command_line": out.strip()[:8192]}

    def terminate_gpu_process(self, pid: int, force: bool = False) -> dict[str, Any]:
        if pid <= 1:
            raise HTTPException(status_code=422, detail="PID không hợp lệ")
        session = self.session()
        if not session["connected"] or not session["username"]:
            raise HTTPException(status_code=409, detail="Chưa kết nối SSH")
        process = next((item for item in self.gpu_processes() if item["pid"] == pid), None)
        if process is None:
            raise HTTPException(status_code=404, detail="PID không còn là process đang dùng GPU")
        if not process_kill_allowed(process["owner"], session["username"]):
            raise HTTPException(status_code=403, detail="Chỉ được dừng process thuộc tài khoản SSH hiện tại")
        expected_user = shlex.quote(str(session["username"]))
        signal = "KILL" if force else "TERM"
        command = "\n".join(
            [
                "set -eu",
                f"pid={pid}",
                f"expected_user={expected_user}",
                'owner=$(ps -p "$pid" -o user= | tr -d "[:space:]")',
                '[ "$owner" = "$expected_user" ] || exit 21',
                'nvidia-smi --query-compute-apps=pid --format=csv,noheader,nounits '
                '| tr -d " " | grep -Fxq "$pid" || exit 22',
                f'kill -{signal} "$pid"',
            ]
        )
        code, _, _ = self.run(command, timeout=15)
        if code == 21:
            raise HTTPException(status_code=403, detail="PID owner đã thay đổi; không gửi tín hiệu")
        if code == 22:
            raise HTTPException(status_code=409, detail="PID không còn dùng GPU; refresh danh sách rồi thử lại")
        if code != 0:
            raise HTTPException(status_code=502, detail="Không dừng được process; kiểm tra quyền SSH và trạng thái PID")
        return {"pid": pid, "owner": process["owner"], "signal": f"SIG{signal}", "state": "signal_sent"}

    def start_service(self, request: ModelStartRequest) -> dict[str, Any]:
        available = {gpu["index"] for gpu in self.gpu_inventory()}
        missing = sorted(set(request.gpu_ids) - available)
        if missing:
            raise HTTPException(status_code=422, detail=f"GPU ID không tồn tại trên máy: {missing}")
        current = self.service_status()
        if current["state"] in {"starting", "running"}:
            raise HTTPException(status_code=409, detail="Đã có vLLM process do GPU_VLLM quản lý; dừng process đó trước")
        executable = shlex.quote(request.vllm_executable)
        available_code, _, _ = self.run(f"command -v {executable} >/dev/null 2>&1", timeout=10)
        use_venv = available_code != 0 and request.vllm_executable == "vllm"
        if use_venv:
            setup = self.setup_status()
            if setup["state"] != "ready":
                raise HTTPException(status_code=409, detail="vLLM chưa được cài xong; xem trạng thái thiết lập sau khi kết nối.")
            executable = '"$root/venv/bin/vllm"'
        elif available_code != 0:
            raise HTTPException(status_code=422, detail=f"Không tìm thấy executable vLLM '{request.vllm_executable}' trên máy GPU.")
        setup_script = shlex.quote('#!/bin/sh\nset -eu\n' f'root="{REMOTE_DIR}"\n')


        config = {
            "model": request.model,
            "vllm_executable": request.vllm_executable,
            "gpu_ids": request.gpu_ids,
            "tensor_parallel_size": len(request.gpu_ids),
            "max_model_len": request.max_model_len,
            "gpu_memory_utilization": request.gpu_memory_utilization,
            "port": request.port,
            "tool_call_parser": request.tool_call_parser,
        }
        argv = [
            "env",
            f"CUDA_VISIBLE_DEVICES={','.join(str(gpu_id) for gpu_id in request.gpu_ids)}",
            request.vllm_executable,
            "serve",
            request.model,
            "--tensor-parallel-size",
            str(len(request.gpu_ids)),
            "--dtype",
            "half",
            "--max-model-len",
            str(request.max_model_len),
            "--gpu-memory-utilization",
            f"{request.gpu_memory_utilization:.2f}",
            "--port",
            str(request.port),
            "--enable-auto-tool-choice",
            "--tool-call-parser",
            request.tool_call_parser,
            "--host",
            "127.0.0.1",
        ]
        remote_config = shlex.quote(json.dumps(config, separators=(",", ":")))
        launch = shlex.join(argv)
        if use_venv:
            launch = launch.replace(shlex.quote(request.vllm_executable), executable, 1)
        script = setup_script + " " + shlex.quote("exec " + launch + "\n")
        command = "\n".join(
            [
                "set -eu",
                f'root="{REMOTE_DIR}"',
                'mkdir -p "$root"',
                'if [ -f "$root/vllm.pid" ]; then old=$(cat "$root/vllm.pid"); '
                'if [ -n "$old" ] && kill -0 "$old" 2>/dev/null; then '
                'echo "already running" >&2; exit 17; fi; fi',
                f"printf '%s' {remote_config} > \"$root/config.json\"",
                f'printf %s {script} > "$root/start-vllm.sh"',
                'chmod 700 "$root/start-vllm.sh"',
                'nohup "$root/start-vllm.sh" > "$root/vllm.log" 2>&1 < /dev/null &',
                'pid=$!',
                'printf "%s\\n" "$pid" > "$root/vllm.pid"',
                'printf "%s" "$pid"',
            ]
        )
        code, out, err = self.run(command, timeout=20)
        if code != 0:
            if "already running" in err:
                raise HTTPException(status_code=409, detail="Đã có process vLLM đang chạy")
            raise HTTPException(status_code=502, detail=f"Không khởi chạy được vLLM: {err.strip()[:400]}")
        return {"state": "starting", "pid": out.strip(), "config": config}

    def service_status(self) -> dict[str, Any]:
        command = "\n".join(
            [
                f'root="{REMOTE_DIR}"',
                'if [ ! -f "$root/vllm.pid" ]; then printf "stopped\\n"; exit 0; fi',
                'pid=$(cat "$root/vllm.pid")',
                'if ! kill -0 "$pid" 2>/dev/null; then rm -f "$root/vllm.pid"; printf "stopped\\n"; exit 0; fi',
                'cmdline=$(ps -p "$pid" -o args= 2>/dev/null || true)',
                'case "$cmdline" in *"vllm serve"*|*"start-vllm.sh"*) ;; *) rm -f "$root/vllm.pid"; printf "stopped\\n"; exit 0 ;; esac',
                'printf "running\\n%s\\n" "$pid"',
                'if [ -f "$root/config.json" ]; then cat "$root/config.json"; else printf "{}"; fi',
            ]
        )
        code, out, _ = self.run(command, timeout=15)
        if code != 0:
            raise HTTPException(status_code=502, detail="Không đọc được trạng thái vLLM")
        lines = out.splitlines()
        state = lines[0].strip() if lines else "stopped"
        if state == "stopped":
            return {"state": "stopped", "pid": None, "ready": False, "config": None}
        pid = lines[1].strip() if len(lines) > 1 else None
        config: dict[str, Any] | None = None
        if len(lines) > 2:
            try:
                config = json.loads("\n".join(lines[2:]))
            except json.JSONDecodeError:
                config = None
        port = config.get("port", 8000) if config else 8000
        probe = shlex.join(
            ["python3", "-c", f"import urllib.request; urllib.request.urlopen('http://127.0.0.1:{int(port)}/v1/models', timeout=2)"]
        )
        check, _, _ = self.run(probe, timeout=5)
        ready = check == 0
        return {"state": "running" if ready else "starting", "pid": pid, "ready": ready, "config": config}

    def stop_service(self) -> dict[str, str]:
        command = "\n".join(
            [
                f'root="{REMOTE_DIR}"',
                'if [ ! -f "$root/vllm.pid" ]; then printf "stopped\\n"; exit 0; fi',
                'pid=$(cat "$root/vllm.pid")',
                'if ! kill -0 "$pid" 2>/dev/null; then rm -f "$root/vllm.pid"; printf "stopped\\n"; exit 0; fi',
                'cmdline=$(ps -p "$pid" -o args= 2>/dev/null || true)',
                'case "$cmdline" in *"vllm serve"*|*"start-vllm.sh"*) kill -TERM "$pid"; printf "stopping\\n" ;; '
                '*) echo "PID file does not point to a vLLM serve process" >&2; exit 18 ;; esac',
            ]
        )
        code, out, err = self.run(command, timeout=15)
        if code == 18:
            raise HTTPException(status_code=409, detail="Không dừng process: PID không khớp vLLM do GPU_VLLM quản lý")
        if code != 0:
            raise HTTPException(status_code=502, detail=f"Không dừng được vLLM: {err.strip()[:300]}")
        return {"state": out.strip() or "stopping"}

    def logs(self) -> str:
        command = f'tail -n 160 "{REMOTE_DIR}/vllm.log" 2>/dev/null || true'
        _, out, _ = self.run(command, timeout=10)
        return out


def _optional_number(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


def parse_gpu_process_utilization(output: str) -> dict[tuple[int, int], float | None]:
    samples: dict[tuple[int, int], float | None] = {}
    for line in output.splitlines():
        columns = line.split()
        if len(columns) < 4 or not columns[0].isdigit() or not columns[1].isdigit():
            continue
        samples[(int(columns[0]), int(columns[1]))] = _optional_number(columns[3])
    return samples


def parse_compute_app_rows(output: str, gpu_id: int) -> list[dict[str, Any]]:
    processes: list[dict[str, Any]] = []
    for row in csv.reader(io.StringIO(output), skipinitialspace=True):
        if len(row) != 3:
            continue
        try:
            pid = int(row[0].strip())
        except ValueError:
            continue
        memory = _optional_number(row[2].strip().strip("[]"))
        processes.append(
            {
                "pid": pid,
                "gpu_ids": [gpu_id],
                "process_name": row[1].strip(),
                "used_memory_mib": int(memory) if memory is not None else None,
            }
        )
    return processes


def process_kill_allowed(owner: str | None, current_user: str | None) -> bool:
    return bool(owner and current_user and current_user not in {"root", "0"} and owner == current_user)


def default_connection_info() -> dict[str, Any]:
    host = os.getenv("GPU_SSH_HOST", "").strip()
    username = os.getenv("GPU_SSH_USERNAME", "").strip()
    try:
        port = int(os.getenv("GPU_SSH_PORT", "22").strip() or "22")
    except ValueError:
        raise HTTPException(status_code=500, detail="GPU_SSH_PORT trong BACKEND/.env phải là số") from None
    password = os.getenv("GPU_SSH_PASSWORD", "")
    key_path = os.getenv("GPU_SSH_PRIVATE_KEY_PATH", "").strip()
    if password and key_path:
        raise HTTPException(status_code=500, detail="Cấu hình đúng một credential mặc định: password hoặc private key")
    return {
        "host": host or None,
        "port": port,
        "username": username or None,
        "has_credentials": bool(password or key_path),
        "auth_method": "password" if password else "private key" if key_path else None,
        "vllm_executable": os.getenv("GPU_VLLM_EXECUTABLE", "vllm").strip() or "vllm",
    }


def connect_default() -> dict[str, Any]:
    info = default_connection_info()
    if not info["host"] or not info["username"] or not info["has_credentials"]:
        raise HTTPException(status_code=409, detail="Cấu hình host, username và password hoặc private key trong BACKEND/.env")
    password = os.getenv("GPU_SSH_PASSWORD", "")
    private_key: str | None = None
    if info["auth_method"] == "private key":
        key_path = Path(os.environ["GPU_SSH_PRIVATE_KEY_PATH"]).expanduser()
        try:
            private_key = key_path.read_text(encoding="utf-8")
        except OSError:
            raise HTTPException(status_code=500, detail="Không đọc được GPU_SSH_PRIVATE_KEY_PATH") from None
    try:
        request = ConnectRequest(
            host=str(info["host"]),
            port=int(info["port"]),
            username=str(info["username"]),
            password=password or None,
            private_key=private_key,
            private_key_passphrase=os.getenv("GPU_SSH_PRIVATE_KEY_PASSPHRASE") or None,
        )
    except ValidationError as exc:
        raise HTTPException(status_code=500, detail="Cấu hình SSH mặc định trong BACKEND/.env không hợp lệ") from exc
    return manager.connect(request)


manager = RemoteManager()


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    manager.disconnect()


app = FastAPI(title="GPU vLLM Manager", version="1.0.0", lifespan=lifespan)
app.mount("/assets", StaticFiles(directory=str(UI_DIR)), name="assets")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(UI_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/api/session")
def get_session() -> dict[str, Any]:
    return manager.session()


@app.get("/api/session/defaults")
def get_default_connection_info() -> dict[str, Any]:
    return default_connection_info()


@app.post("/api/session/connect-default")
def connect_default_route() -> dict[str, Any]:
    return connect_default()


@app.post("/api/session/connect")
def connect(request: ConnectRequest) -> dict[str, Any]:
    return manager.connect(request)


@app.delete("/api/session")
def disconnect() -> dict[str, bool]:
    return manager.disconnect()

@app.get("/api/setup")
def setup_status_route() -> dict[str, str]:
    return manager.setup_status()

@app.get("/api/processes")
def get_gpu_processes() -> dict[str, Any]:
    return {"current_user": manager.session()["username"], "processes": manager.gpu_processes()}

@app.get("/api/processes/{pid}/command")
def get_gpu_process_command(pid: int) -> dict[str, str]:
    return manager.gpu_process_command(pid)


@app.post("/api/processes/{pid}/stop")
def stop_gpu_process(pid: int, request: StopProcessRequest) -> dict[str, Any]:
    return manager.terminate_gpu_process(pid, force=request.force)


@app.get("/api/gpus")
def get_gpus() -> dict[str, Any]:
    return {"gpus": manager.gpu_inventory()}


@app.get("/api/service")
def get_service() -> dict[str, Any]:
    return manager.service_status()


@app.post("/api/service")
def start_service(request: ModelStartRequest) -> dict[str, Any]:
    return manager.start_service(request)


@app.delete("/api/service")
def stop_service() -> dict[str, str]:
    return manager.stop_service()


@app.get("/api/logs")
def get_logs() -> dict[str, str]:
    return {"text": manager.logs()}
