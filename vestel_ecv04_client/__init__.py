"""Vestel EVC04 client to interact with the charger web interface."""
from dataclasses import dataclass
import logging
from typing import Optional

from aiohttp import CookieJar

from .core import (
    CurrentSelection,
    PhasesAndCurrent,
    PhasesSelection,
    get_phases_and_current_selection,
    login,
    query_main_page,
    set_phases_and_current,
)

_LOGGER = logging.getLogger(__name__)


class VestelCommunicationError(RuntimeError):
    """Raised when the charger cannot provide or accept a valid state."""


@dataclass
class ECV04ClientConfig:
    """Dataclass for the configuration of the Vestel Charger."""

    host: str
    user: str
    password: str

    def __post_init__(self):
        """Post init method to ensure that the host has the correct format."""
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        if not self.host.endswith("/"):
            self.host += "/"


@dataclass
class VestelChargerClient:
    """Class to interact with the Vestel Charger."""

    config: ECV04ClientConfig
    cookies: Optional[CookieJar] = None
    _last_state: Optional[PhasesAndCurrent] = None

    async def login(self):
        """Login to the Vestel Charger and store the session cookies."""
        self.cookies = await login(
            self.config.host, self.config.user, self.config.password
        )
        if self.cookies is None:
            # Proper logging should be added here
            _LOGGER.error("Login failed")
            return False
        return True

    async def get_phases_and_current(self) -> PhasesAndCurrent:
        """Get the current phases and current setting from the charger."""
        for _attempt in range(2):
            if self.cookies is None and not await self.login():
                continue

            html_content = await query_main_page(self.config.host, self.cookies)
            state = get_phases_and_current_selection(html_content)
            if state is not None:
                self._last_state = state
                return state

            # Force a fresh login for the retry; never parse a missing response.
            self.cookies = None

        raise VestelCommunicationError("Could not read a valid state from the Vestel charger")

    async def get_current_state(self) -> Optional[PhasesAndCurrent]:
        """Return the last known state of the charger and try to update it if None."""
        if self._last_state is None:
            return await self.get_phases_and_current()
        return self._last_state

    async def set_phases_and_current(
        self,
        phases: Optional[PhasesSelection] = None,
        max_current: Optional[CurrentSelection] = None,
    ) -> PhasesAndCurrent:
        """Set the charger's phases and current setting."""
        assert not (
            phases is None and max_current is None
        ), "Either phases or max_current must be set"

        if None in (phases, max_current):
            current_state = await self.get_current_state()
            assert current_state is not None, "Could not get current state"
            if phases is None:
                phases = current_state.num_phases
            if max_current is None:
                max_current = current_state.current

        # check if values are an enum instance, else wrap as enum instance
        if not isinstance(phases, PhasesSelection):
            phases = PhasesSelection(phases)
        if not isinstance(max_current, CurrentSelection):
            max_current = CurrentSelection(max_current)

        for _attempt in range(2):
            if self.cookies is None and not await self.login():
                continue

            result = await set_phases_and_current(
                self.config.host, self.cookies, phases, max_current
            )
            if result is not None:
                self._last_state = result
                return result

            self.cookies = None

        raise VestelCommunicationError("Setting the Vestel phases and current failed")



