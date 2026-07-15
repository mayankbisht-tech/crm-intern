const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export const api = {
  async sendChat(hcpId, message) {
    const res = await fetch(`${API_URL}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ hcp_id: hcpId, message }),
    });
    if (!res.ok) throw new Error('Chat request failed');
    return res.json();
  },

  async getHCP(hcpId) {
    const res = await fetch(`${API_URL}/hcp/${hcpId}`);
    if (!res.ok) throw new Error('Failed to fetch HCP');
    return res.json();
  },

  async listHCPs() {
    const res = await fetch(`${API_URL}/hcp`);
    if (!res.ok) throw new Error('Failed to list HCPs');
    return res.json();
  },

  async createHCP(hcpData) {
    const res = await fetch(`${API_URL}/hcp`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(hcpData),
    });
    // Return null on 400 (duplicate) instead of throwing
    if (res.status === 400) return null;
    if (!res.ok) throw new Error('Failed to create HCP');
    return res.json();
  },
};
