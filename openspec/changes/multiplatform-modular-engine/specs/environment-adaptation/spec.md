# Spec Delta

## Purpose

Enables the application to automatically detect the host operating system, memory resources, and containerization environment, adapting worker concurrency and storage paths without manual configuration.

## ADDED Requirements

### Requirement: Platform and runtime auto-detection
The system SHALL identify the runtime platform as either Termux (Android), a containerized cloud environment (Docker, Railway, Render), or standard Linux VPS upon initialization.

#### Scenario: Running inside Termux on Android
- **WHEN** the system starts and `$PREFIX` contains Termux paths or `/data/data/com.termux` exists
- **THEN** platform is classified as Termux, Chromium/Playwright usage is flagged disabled, and wake-lock management is activated

#### Scenario: Running inside Docker or Cloud Container
- **WHEN** the system starts and `/.dockerenv` exists or container environment variables (`RAILWAY_ENVIRONMENT`, `RENDER`) are set
- **THEN** platform is classified as Container and default storage routes to container data paths

#### Scenario: Running on standard Linux VPS
- **WHEN** the system starts on standard Linux without Termux or container indicators
- **THEN** platform is classified as Linux VPS

### Requirement: Dynamic worker pool scaling
The system SHALL inspect available system memory and scale worker queue concurrency to protect constrained devices from Out-Of-Memory (OOM) termination.

#### Scenario: Constrained memory on mobile Termux or low-spec VPS
- **WHEN** the system detects available RAM is below 2048 MB or platform is Termux
- **THEN** worker pool size SHALL be set to exactly 1 concurrent worker

#### Scenario: Sufficient memory on VPS
- **WHEN** the system runs on standard Linux with available RAM equal to or greater than 2048 MB
- **THEN** worker pool size SHALL default to 2 or more workers proportional to CPU cores

### Requirement: Termux background wake lock management
The system SHALL acquire an Android wake lock when operating on Termux to prevent CPU sleep during background execution and release it on shutdown.

#### Scenario: Startup in Termux
- **WHEN** the service starts on Termux
- **THEN** `termux-wake-lock` SHALL be invoked to prevent Android CPU sleep

#### Scenario: Clean shutdown in Termux
- **WHEN** the service receives termination signals (SIGINT, SIGTERM)
- **THEN** `termux-wake-unlock` SHALL be invoked before the process exits

### Requirement: Storage directory resolution
The system SHALL determine writeable storage directories for downloads and databases according to the detected environment.

#### Scenario: Termux storage resolution
- **WHEN** running in Termux
- **THEN** the system SHALL prefer `/sdcard/Download` or `~/storage/downloads` when permissions exist, falling back to local storage

#### Scenario: Container or Linux storage resolution
- **WHEN** running in a container or Linux VPS
- **THEN** the system SHALL resolve storage to configured `DATA_DIR` or `./downloads`
