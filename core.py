"""Core functionality for the Vestel EVC04 Charger."""

import logging
from dataclasses import dataclass
from enum import IntEnum
from typing import Optional

import aiohttp
from bs4 import BeautifulSoup

_LOGGER = logging.getLogger(__name__)


class PhasesSelection(IntEnum):
    """Enum for the selection of the number of phases. 1 for single phase, 3 for three phases."""

    single = 1
    three = 3


class CurrentSelection(IntEnum):
    """Enum for the selection of the current limit."""

    six = 6
    seven = 7
    eight = 8
    nine = 9
    ten = 10
    eleven = 11
    twelve = 12
    thirteen = 13
    fourteen = 14
    fifteen = 15
    sixteen = 16


@dataclass
class PhasesAndCurrent:
    """Dataclass for the number of phases and the current setting."""

    num_phases: PhasesSelection
    current: CurrentSelection


async def login(host: str, username, password) -> Optional[aiohttp.CookieJar]:
    """Login to the Vestel Charger and return the session cookies if successful."""
    if not host.endswith("/"):
        host += "/"

    default_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
        "origin": host.rstrip("/"),
    }

    async with aiohttp.ClientSession() as session:
        await session.get(host, headers=default_headers, timeout=10)
        response = await session.post(
            host,
            data={"username": username, "pass": password, "button_login": "LOG IN"},
            headers={
                "content-type": "application/x-www-form-urlencoded",
                **default_headers,
            },
            timeout=10,
        )
        text = await response.text()
        if "User authentication failed!" in text:
            return None
        if response.status in (200, 302):
            return session.cookie_jar
        return None


async def query_main_page(host: str, cookies: aiohttp.CookieJar) -> Optional[str]:
    """Query the main page of the Vestel Charger and return the content of the response if successful, else None."""
    # get url and return content of response
    default_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
        "origin": host.rstrip("/"),
    }
    async with aiohttp.ClientSession(cookie_jar=cookies) as session:
        response = await session.get(host + "/index_main.php", headers=default_headers, timeout=10)
        # check if a redirect to / is contained in the response header -> not authorized

        if response.status not in (200, 302):
            return None

        text = await response.text()
        if "User authentication failed!" in text:
            return None

        return text


async def set_phases_and_current(
    url: str,
    cookies: aiohttp.CookieJar,
    num_phases: PhasesSelection,
    current: CurrentSelection,
) -> Optional[PhasesAndCurrent]:
    """Set the number of phases and the current setting of the Vestel Charger and return the new settings if successful, else None."""

    phase_selection = 1 if num_phases == PhasesSelection.three else 0
    async with aiohttp.ClientSession(cookie_jar=cookies) as session:
        response = await session.post(
            url + "/index_main.php",
            data={
                "currentLimiterPhaseSelection": phase_selection,
                "currentLimiterValue": int(current),
                "button_current_limiter_settings": "Submit",
            },
            timeout=10,
        )
        if response.status in (200, 302):
            text = await response.text()
            if "User authentication failed!" in text:
                _LOGGER.error("User authentication failed!")
                return None
            return get_phases_and_current_selection(text)
        else:
            _LOGGER.error("Unexpected response status: %s", response.status)
            return None


def get_phases_and_current_selection(
    main_page_content: str,
) -> Optional[PhasesAndCurrent]:
    """Extract the number of phases and the current setting from the main page content and return the settings if successful, else None."""
    try:
        soup = BeautifulSoup(main_page_content, "lxml")
    except ValueError as e:
        _LOGGER.error("Failed to parse HTML content: %s", e)
        return None
    select_tag = soup.find("select", id="currentLimiterPhaseSelection")
    if select_tag is None:
        return None
    selected_option = select_tag.find("option", selected=True)
    if selected_option is None:
        return None
    phases_selection = selected_option["value"]
    assert phases_selection in (
        "0",
        "1",
    ), f"phases_selection must be 0 or 1, but got {phases_selection}"

    # extract the value of the input tag with id currentLimiterValue
    input_tag = soup.find("input", id="currentLimiterValue")
    if input_tag is None:
        return None
    current = int(input_tag["value"])
    assert 6 <= current <= 16, f"current must be between 6 and 16, but got {current}"

    return PhasesAndCurrent(num_phases=1 if phases_selection == "0" else 3, current=current)
