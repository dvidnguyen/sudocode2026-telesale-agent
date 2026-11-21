import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from main import (
    ConnectRequest,
    ModelStartRequest,
    default_connection_info,
    parse_compute_app_rows,
    parse_gpu_process_utilization,
    process_kill_allowed,
)


class DefaultConnectionTests(unittest.TestCase):
    def test_default_metadata_never_returns_the_password(self):
        env = {
            "GPU_SSH_HOST": "gpu.example.edu",
            "GPU_SSH_PORT": "10023",
            "GPU_SSH_USERNAME": "student",
            "GPU_SSH_PASSWORD": "rotated-local-secret",
        }
        with patch.dict(os.environ, env, clear=True):
            config = default_connection_info()
        self.assertEqual(config["host"], "gpu.example.edu")
        self.assertEqual(config["port"], 10023)
        self.assertEqual(config["username"], "student")
        self.assertTrue(config["has_credentials"])
        self.assertNotIn("rotated-local-secret", repr(config))
        self.assertNotIn("password", config)

    def test_default_port_must_be_numeric(self):
        with patch.dict(os.environ, {"GPU_SSH_PORT": "invalid"}, clear=True):
            with self.assertRaises(HTTPException):
                default_connection_info()


class RequestValidationTests(unittest.TestCase):
    def test_ssh_requires_exactly_one_auth_method(self):
        with self.assertRaises(ValidationError):
            ConnectRequest(host="gpu.example.edu", username="student")
        with self.assertRaises(ValidationError):
            ConnectRequest(host="gpu.example.edu", username="student", password="secret", private_key="key")

    def test_model_id_rejects_shell_metacharacters(self):
        with self.assertRaises(ValidationError):
            ModelStartRequest(model="Qwen/model; touch /tmp/pwned", gpu_ids=[0, 1])

    def test_vllm_executable_accepts_absolute_path_and_rejects_shell_input(self):
        executable = "/home/huynq/.venvs/vllm/bin/vllm"
        request = ModelStartRequest(gpu_ids=[0], vllm_executable=executable)
        self.assertEqual(request.vllm_executable, executable)
        with self.assertRaises(ValidationError):
            ModelStartRequest(gpu_ids=[0], vllm_executable="vllm; touch /tmp/pwned")


    def test_gpu_ids_must_be_unique_and_nonnegative(self):
        with self.assertRaises(ValidationError):
            ModelStartRequest(gpu_ids=[0, 0])
        with self.assertRaises(ValidationError):
            ModelStartRequest(gpu_ids=[-1])

    def test_tensor_parallel_uses_between_one_and_four_gpus(self):
        with self.assertRaises(ValidationError):
            ModelStartRequest(gpu_ids=[])
        with self.assertRaises(ValidationError):
            ModelStartRequest(gpu_ids=[0, 1, 2, 3, 4])


class GPUProcessTests(unittest.TestCase):
    def test_gpu_utilization_separates_gpus_and_preserves_unavailable(self):
        rows = "# gpu pid type sm mem\n0 42 C 93 82\n2 42 C - -\n3 - - - -\n"
        self.assertEqual(parse_gpu_process_utilization(rows), {(0, 42): 93.0, (2, 42): None})

    def test_compute_process_rows_include_gpu_and_handle_unknown_memory(self):
        processes = parse_compute_app_rows("321, python3, 4096\n322, vllm, N/A\n", gpu_id=2)
        self.assertEqual(processes[0], {
            "pid": 321,
            "gpu_ids": [2],
            "process_name": "python3",
            "used_memory_mib": 4096,
        })
        self.assertIsNone(processes[1]["used_memory_mib"])

    def test_only_the_ssh_user_can_stop_a_process(self):
        self.assertTrue(process_kill_allowed("huynq", "huynq"))
        self.assertFalse(process_kill_allowed("other-user", "huynq"))
        self.assertFalse(process_kill_allowed(None, "huynq"))
        self.assertFalse(process_kill_allowed("root", "root"))


if __name__ == "__main__":
    unittest.main()
