"""Runs fakeredis in server mode in its own process, as the demo will."""

import multiprocessing
from collections.abc import Iterator
from contextlib import contextmanager
from multiprocessing.connection import Connection

from fakeredis import TcpFakeServer


def _serve(port_sender: Connection) -> None:
    server = TcpFakeServer(("127.0.0.1", 0))
    port_sender.send(server.server_address[1])
    server.serve_forever()


@contextmanager
def fakeredis_server() -> Iterator[int]:
    """Starts an empty server on a free port, and yields the port."""
    context = multiprocessing.get_context("spawn")
    port_receiver, port_sender = context.Pipe(duplex=False)
    process = context.Process(target=_serve, args=(port_sender,), daemon=True)
    process.start()
    port_sender.close()  # So recv() fails instead of hanging if the server can't start.
    try:
        yield port_receiver.recv()
    finally:
        process.kill()
        process.join()
