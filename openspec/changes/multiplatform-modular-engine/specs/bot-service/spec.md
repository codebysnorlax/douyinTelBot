# Spec Delta

## Purpose

Defines the Telegram bot service, background worker execution, in-flight task deduplication, SQLite file caching, and dual CLI execution interfaces for Douyin media downloads.

## ADDED Requirements

### Requirement: Telegram bot lifecycle and background worker execution
The system SHALL run as a persistent background worker utilizing Telegram long-polling without requiring an open HTTP port.

#### Scenario: Background polling in container
- **WHEN** the bot container starts in Docker, Railway, or Render without an exposed web port
- **THEN** the bot SHALL establish Telegram polling and process incoming messages continuously

#### Scenario: Graceful shutdown
- **WHEN** the process receives SIGTERM or SIGINT
- **THEN** ongoing downloads SHALL be permitted to finalize and worker threads terminated cleanly

### Requirement: In-flight request deduplication and SQLite file caching
The system SHALL cache delivered Telegram `file_id` values in SQLite and merge simultaneous requests for the same media into a single download task.

#### Scenario: Cached video requested
- **WHEN** a user requests a video ID that exists in SQLite with an active `telegram_file_id`
- **THEN** the system SHALL re-send the cached file ID within 1 second without downloading the file again

#### Scenario: Concurrent duplicate requests
- **WHEN** multiple users request the exact same post simultaneously
- **THEN** the system SHALL merge the tasks into one worker download and broadcast the resulting media to all requesters

### Requirement: Admin control panel and monitoring
The system SHALL provide an administrative inline dashboard restricted to the authorized administrator user ID.

#### Scenario: Admin accesses dashboard
- **WHEN** the configured admin user sends `/menu` or `/status`
- **THEN** the system SHALL render interactive inline buttons with system health, RAM usage, queue metrics, and user analytics

#### Scenario: Non-admin user interacts with admin commands
- **WHEN** an unauthorized user sends admin commands
- **THEN** the command menu SHALL not be visible and access SHALL be restricted

### Requirement: Dual CLI and backward-compatible execution
The system SHALL provide a unified Python CLI (`python -m src.cli`) and support the legacy `douyin-dl.sh` and `bot.py` entrypoints.

#### Scenario: Running via shell wrapper
- **WHEN** a user invokes `./douyin-dl.sh <URL>`
- **THEN** the script SHALL delegate execution to `src.cli` and download the requested media to terminal
