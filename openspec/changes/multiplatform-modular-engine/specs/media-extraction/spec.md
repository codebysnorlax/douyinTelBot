# Spec Delta

## Purpose

Provides resilient extraction and download of Douyin video streams and multi-photo albums using a multi-tiered pipeline prioritizing lightweight, cookie-optional HTTP and native yt-dlp mechanisms before any headless browser fallback.

## ADDED Requirements

### Requirement: Multi-tier fallback extraction pipeline
The system SHALL attempt extraction through progressively deeper tiers (Tier 0 Fast HTTP/Mobile API -> Tier 1 yt-dlp -> Tier 2 Headless Browser) and return the first successful result.

#### Scenario: Tier 0 success
- **WHEN** a valid Douyin link is processed and Tier 0 resolves video metadata and stream URL
- **THEN** extraction succeeds immediately without invoking yt-dlp or browser processes

#### Scenario: Tier 0 failure with Tier 1 success
- **WHEN** Tier 0 fails due to anti-bot challenge or empty payload
- **THEN** the system SHALL invoke Tier 1 (yt-dlp) and return extracted media

#### Scenario: Complete pipeline failure
- **WHEN** all available tiers fail to extract media
- **THEN** the system SHALL return a clean diagnostic error message without unhandled stack traces

### Requirement: Cookie-optional Tier 0 mobile API and SSR parsing
The system SHALL attempt Tier 0 extraction using mobile user-agent headers and Next.js SSR parsing regardless of whether session cookies are present.

#### Scenario: Extraction without cookies
- **WHEN** no session cookies are configured
- **THEN** Tier 0 SHALL still execute HTTP requests and parse available public SSR metadata

#### Scenario: Extraction with cookies
- **WHEN** session cookies are provided via file, environment variable, or Telegram command
- **THEN** Tier 0 SHALL attach cookies to request headers to bypass verification challenges

### Requirement: Zero-browser Tier 1 yt-dlp extraction
The system SHALL utilize `yt-dlp`'s native Douyin extractor as an intermediate zero-browser extraction tier.

#### Scenario: Fast HTTP misses but yt-dlp extracts
- **WHEN** Tier 0 is unable to parse the video stream
- **THEN** the system SHALL pass the resolved URL to yt-dlp and extract stream URLs without launching a browser

### Requirement: Guarded Tier 2 headless browser execution
The system SHALL execute headless Playwright browser extraction only when explicitly supported by the platform and sufficient free memory is available.

#### Scenario: Termux bypasses browser
- **WHEN** the host platform is Termux
- **THEN** Tier 2 browser extraction SHALL be skipped completely to prevent mobile crashes

#### Scenario: Low memory VPS bypasses browser
- **WHEN** available system memory is below 800 MB
- **THEN** Tier 2 browser extraction SHALL be bypassed and an informative error returned if Tier 0 and Tier 1 fail

### Requirement: Photo album and companion audio extraction
The system SHALL extract all individual full-resolution images and the companion background audio track for Douyin image note posts.

#### Scenario: Photo album post detected
- **WHEN** the target post is an image note album
- **THEN** all images SHALL be downloaded and companion audio saved as MP3 if present
