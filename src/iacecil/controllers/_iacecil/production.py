"""
ia.cecil

Copyleft 2012-2026 Iuri Guilherme <https://iuri.neocities.org/>

This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston,
MA 02110-1301, USA.
"""

import locale, logging, sys

DEFAULT_LOCALE_FALLBACKS: tuple[str, ...] = (
    "C.UTF-8",
    "en_US.UTF-8",
    "en_GB.UTF-8",
    "C",
)


def configure_locale(
    preferred: str | None,
    logger: logging.Logger | None = None,
    fallbacks: tuple[str, ...] = DEFAULT_LOCALE_FALLBACKS,
) -> str | None:
    """Set LC_ALL to ``preferred``, falling back when it is unavailable.

    Tries ``preferred`` first and then ``fallbacks`` in order (skipping empty
    and duplicate entries), returning the locale that succeeded or ``None``
    if none could be applied.
    """
    log = logger or logging.getLogger(__name__)
    candidates: list[str] = []
    for candidate in (preferred, *fallbacks):
        if candidate and candidate not in candidates:
            candidates.append(candidate)

    for index, candidate in enumerate(candidates):
        try:
            locale.setlocale(locale.LC_ALL, candidate)
        except locale.Error as err:
            if index == 0 and preferred and candidate == preferred:
                log.warning(
                    "Locale %s unavailable (%s); trying fallback locales.",
                    candidate,
                    err,
                )
            else:
                log.debug("Fallback locale %s unavailable: %s", candidate, err)
            continue
        if candidate != preferred:
            log.info("Using fallback locale %s.", candidate)
        return candidate

    log.error("Could not set any locale from candidates: %s", candidates)
    return None

def configure_persistence(configs) -> None:
    """Set up how this process opens storage, before any route runs.

    Shared stores follow the bots' zeo sections, as in every unit. Legacy
    stores are read-only here: the connector unit's plugins write them,
    FileStorage allows one writer, and a read-only open takes no lock —
    so an admin page load can never take the lock a plugin needs.
    """
    from ..persistence import storage, zodb_orm
    storage.configure_from_configs(configs)
    zodb_orm.read_only = True


def run_web(*argv) -> None:
    """Run the web unit: uvicorn + Quart, and nothing else.

    The supervisor spawns this as one of its children. It used to be
    module-level code that ran on import and also started every
    connector; the connectors are their own unit now, so a crash here
    stops only the web app (R2, R6).

    Configuration crosses the process boundary as argv: this process
    reads `instance/` itself rather than receiving live objects.
    """
    argv = list(argv) or list(sys.argv)
    try:
        # ~ from natsort import natsorted
        # ~ import iacecil
        # ~ import sys
        # ~ import glob
        # ~ import asyncio
        import uvicorn
        import quart_flask_patch
        from importlib import import_module
        from pydantic_settings import BaseSettings
        from quart import Quart
        from typing import Union
        from ... import (
            commit,
            name,
            version,
        )
        from ...config import (
            DefaultBotConfig,
            ProductionConfig,
        )
        from ...views.quart_app import quart_startup
        from ...views.quart_app.identity import build_bot_identities
        
        logging.info(f"Starting {name} v{version} ({commit})...")
    
        logging.debug("Loading configuration from .env files...")
        config: BaseSettings = ProductionConfig()
        default_bot_config: BaseSettings = DefaultBotConfig()
        try:
            default_bot: object = import_module('.default', 'instance.bots')
            DefaultBotConfig: object = default_bot.DefaultBotConfig
            default_bot_config: BaseSettings = DefaultBotConfig()
        except Exception as e:
            logging.error("Default bot configuration not found")
            logging.exception(e)
    
        logging.debug("Setting log level...")
        log_level: str = 'info'
        try:
            log_level = config.log_level
        except Exception as e:
            logging.warning(f"""Logging level not informed, assuming \
    {log_level}""")
            logging.exception(e)
        logging.basicConfig(level = getattr(logging, log_level.upper()))
        logger: object = logging.getLogger(name)
    
        logger.debug(f"Setting locale to {config.locale}...")
        configure_locale(config.locale, logger=logger)
    
        try:
            _bots: object = import_module(f"instance._bots_{argv[2]}")
            bots: list = _bots.bots
        except Exception as e:
            logger.exception(e)
            logger.error("Supplied list not found, using default _bots.py")
            try:
                from instance._bots import bots
            except Exception as e:
                logger.exception(e)
                logger.error("Bot list not set! Please RTFM")
                bots: list = ['default']
        modules: list = [import_module('.' + bot, 'instance.bots') \
            for bot in bots]
        configs: dict = {
            module.__name__.split('.')[2]: \
            (getattr(module, 'BotConfig')() \
            if hasattr(module, 'BotConfig') \
            else default_bot_config) \
            for module in modules
        }
        ## Before the app is built: a route that opened storage first
        ## would open it the wrong way.
        configure_persistence(configs)
        logger.debug(f"""\
    Loaded configuration for bots: {bots}\n\
    Bots listed: {len(bots)}, \
    imported: {len(modules)}, \
    configured: {len(configs)}\n\
    bots that were not configured: {[bot for bot in bots if not bot in configs]}\
    """)
    
        ### ia.cecil
        ## Current implementation of script is using aiogram as middleware into 
        ## a quart app
        def get_app(
            config: BaseSettings,
            configs: list[BaseSettings],
            bots: list,
        ) -> Quart:
            """Return Quart App with provided configurations"""
            return quart_startup(
                config.quart,
                build_bot_identities(configs),
            )
    
        def run_app(quart_app: Quart) -> None:
            """Run provided Quart App (blocking)"""
            quart_app.run()
    
        # ~ app: Quart = quart_startup(
            # ~ config.quart,
            # ~ aiogram_startup(
                # ~ config.bots,
                # ~ ['iacecil'],
            # ~ ),
        # ~ )
    
        app: Quart = get_app(config, configs, bots)
        setattr(app, 'canonical', config.canonical)
        # ~ setattr(app, 'iacecil_config', config)
        # ~ setattr(app, 'furhat', config.furhat)
        try:
            uvicorn.run(
                app,
                uds = config.socket,
                forwarded_allow_ips = config.forwarded_allow_ips,
                proxy_headers = True,
                timeout_keep_alive = config.timeout_keep_alive,
                log_level = config.log_level.lower(),
                reload = config._reload,
            )
        except Exception as e:
            logger.exception(e)
            try:
                uvicorn.run(
                    app,
                    host = config.host,
                    port = int(config.port),
                    log_level = config.log_level.lower(),
                    reload = config._reload,
                )
            except Exception as e:
                logger.error("""Neither socket or hostname is set in \
    configuration file, uvicorn therefore can't start!""")
                logger.exception(e)
        logger.info(f"Finishing {name}")
    except Exception as e:
        logging.exception(e)
        sys.exit("RTFM")
