// Link to a pinned document on IPFS.
//
// The backend owns the gateway URL (settings.pinata_gateway_url) and
// redirects /ipfs/{cid} to it, so the gateway is configured in exactly one
// place instead of being hardcoded in every page.

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export const ipfsUrl = (cid) => `${API_URL}/ipfs/${encodeURIComponent(cid || '')}`;
