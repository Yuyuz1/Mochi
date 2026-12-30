"""A single hotspot change for the current authenticated connection."""
import time


def valid_password(value):
    return (isinstance(value, str) and 8 <= len(value) <= 63
            and all('!' <= char <= '~' for char in value))


class PasswordChange:
    """Keep the command out of persistent settings, notifications and the retry queue."""
    def __init__(self, password):
        self.token = object()
        self.command = 'APKEY ' + password.encode('ascii').hex()
        self.deadline = None

    async def send_once(self, link):
        if self.command is None:
            return
        command, self.command = self.command, None
        try:
            await link.send(command)
        except Exception:
            # Transport errors may include the attempted write.
            raise ConnectionError('未确认热点密码，请重新连接并在小屏上查看') from None
        self.deadline = time.monotonic() + 5

    def response(self, message):
        if self.deadline is None:
            return
        if time.monotonic() >= self.deadline:
            # ACKs do not carry request IDs. Reopen the link before another
            # request so a late reply cannot confirm a different password.
            raise ConnectionError('小屏未确认密码，请重新连接并查看热点信息')
        return {'APKEY OK': 'saved', 'APKEY SAME': 'same', 'APKEY ERROR': 'failed'}.get(message)
