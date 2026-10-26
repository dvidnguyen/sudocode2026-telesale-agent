"""Cửa vào của agent: API, CLI, runner eval... Mỏng, không chứa logic AI.

Mọi gateway chỉ gọi `app.CallAgent` (start_call → respond → end_call), nên hành vi
giống nhau dù khách vào từ kênh nào.
"""
