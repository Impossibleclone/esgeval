// Client-side limits, mirroring the server configuration.
//
// The backend is the authority (backend/app/config.py → MAX_UPLOAD_MB, and
// it answers 413 when a file is too large); the frontend only checks early so
// the user is not left waiting for a long upload to fail.

export const MAX_UPLOAD_MB = 50;
