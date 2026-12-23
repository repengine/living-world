"""The campaign server exposes no private research routes."""

from fastapi import FastAPI

from ..application.journal import Ledger
from ..application.library import home
from . import player


def create() -> FastAPI:
    return player(Ledger(home()))
