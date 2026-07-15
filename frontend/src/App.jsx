import React, { useState, useEffect } from 'react';
import { useDispatch } from 'react-redux';
import { HCPForm } from './components/HCPForm';
import { ChatPanel } from './components/ChatPanel';
import { api } from './api';

function App() {
  const dispatch = useDispatch();
  const [hcpList, setHcpList] = useState([]);
  const [selectedHcpId, setSelectedHcpId] = useState(null);
  const [showNewHcpForm, setShowNewHcpForm] = useState(false);
  const [newHcpForm, setNewHcpForm] = useState({
    name: '',
    specialty: '',
    license_number: '',
    organization: '',
    email: '',
    phone: '',
  });

  // Load HCPs on mount
  useEffect(() => {
    loadSampleHCPs();
  }, []);

  // Whenever the selected HCP changes, fetch its full profile and populate the left panel
  useEffect(() => {
    if (!selectedHcpId) return;
    api.getHCP(selectedHcpId)
      .then(data => {
        dispatch({
          type: 'UPDATE_FORM_STATE',
          payload: {
            hcp: data.hcp,
            currentInteraction: data.current_interaction,
            complianceFlags: data.compliance_flags || [],
            followUps: data.follow_ups || [],
          },
        });
      })
      .catch(err => console.error('Failed to fetch HCP profile:', err));
  }, [selectedHcpId]);

  const loadSampleHCPs = async () => {
    try {
      const existing = await api.listHCPs();
      if (existing && existing.length > 0) {
        setHcpList(existing);
        setSelectedHcpId(existing[0].id);
        dispatch({ type: 'SET_HCP_ID', payload: existing[0].id });
        return;
      }

      // No HCPs yet — create the sample one
      const sampleHcp = await api.createHCP({
        name: 'Dr. Emily Johnson',
        specialty: 'Endocrinology',
        license_number: 'MD-001-2024',
        organization: 'Boston Medical Center',
        email: 'emily.johnson@bmc.org',
        phone: '617-555-0101',
      });

      if (sampleHcp) {
        setHcpList([sampleHcp]);
        setSelectedHcpId(sampleHcp.id);
        dispatch({ type: 'SET_HCP_ID', payload: sampleHcp.id });
      }
    } catch (error) {
      console.error('Failed to load sample HCPs:', error);
    }
  };

  const handleSelectHcp = (hcpId) => {
    setSelectedHcpId(hcpId);
    dispatch({ type: 'SET_HCP_ID', payload: hcpId });
    dispatch({ type: 'CLEAR_CHAT' });
  };

  const handleCreateHcp = async (e) => {
    e.preventDefault();
    try {
      const newHcp = await api.createHCP(newHcpForm);

      if (!newHcp) {
        throw new Error("API returned null");
      }

      setHcpList(prev => [...prev, newHcp]);
      setNewHcpForm({
        name: '',
        specialty: '',
        license_number: '',
        organization: '',
        email: '',
        phone: '',
      });
      setShowNewHcpForm(false);
      handleSelectHcp(newHcp.id);
    } catch (error) {
      alert(`Failed to create HCP: ${error.message}`);
    }
  };

  return (
    <div style={styles.app}>
      {/* Header */}
      <header style={styles.header}>
        <h1 style={styles.appTitle}>HCP Engagement CRM</h1>
      </header>

      {/* Main Content */}
      <div style={styles.mainContent}>
        {/* Left Panel: HCP Form (Read-Only) */}
        <div style={styles.leftPanel}>
          <HCPForm />
        </div>

        {/* Right Panel: Chat + HCP Selector */}
        <div style={styles.rightPanel}>
          <div style={styles.hcpSelector}>
            <label style={styles.selectorLabel}>Select HCP:</label>
            <select
              value={selectedHcpId || ''}
              onChange={(e) => handleSelectHcp(parseInt(e.target.value))}
              style={styles.select}
            >
              <option value="">-- Choose HCP --</option>
              {hcpList
                .filter(Boolean)
                .map(hcp => (
                <option key={hcp.id} value={hcp.id}>
                  {hcp.name} (ID: {hcp.id})
                </option>
              ))}
            </select>
            <button
              onClick={() => setShowNewHcpForm(!showNewHcpForm)}
              style={styles.newHcpBtn}
            >
              {showNewHcpForm ? 'Cancel' : '+ New HCP'}
            </button>
          </div>

          {/* New HCP Form */}
          {showNewHcpForm && (
            <form onSubmit={handleCreateHcp} style={styles.newHcpForm}>
              <h3>Create New HCP</h3>
              <input
                type="text"
                placeholder="Name"
                value={newHcpForm.name}
                onChange={(e) => setNewHcpForm({ ...newHcpForm, name: e.target.value })}
                required
                style={styles.input}
              />
              <input
                type="text"
                placeholder="Specialty"
                value={newHcpForm.specialty}
                onChange={(e) => setNewHcpForm({ ...newHcpForm, specialty: e.target.value })}
                style={styles.input}
              />
              <input
                type="text"
                placeholder="License #"
                value={newHcpForm.license_number}
                onChange={(e) => setNewHcpForm({ ...newHcpForm, license_number: e.target.value })}
                style={styles.input}
              />
              <input
                type="text"
                placeholder="Organization"
                value={newHcpForm.organization}
                onChange={(e) => setNewHcpForm({ ...newHcpForm, organization: e.target.value })}
                style={styles.input}
              />
              <input
                type="email"
                placeholder="Email"
                value={newHcpForm.email}
                onChange={(e) => setNewHcpForm({ ...newHcpForm, email: e.target.value })}
                style={styles.input}
              />
              <input
                type="tel"
                placeholder="Phone"
                value={newHcpForm.phone}
                onChange={(e) => setNewHcpForm({ ...newHcpForm, phone: e.target.value })}
                style={styles.input}
              />
              <button type="submit" style={styles.submitBtn}>Create HCP</button>
            </form>
          )}

          {/* Chat Panel */}
          <ChatPanel />
        </div>
      </div>
    </div>
  );
}

const styles = {
  app: {
    display: 'flex',
    flexDirection: 'column',
    height: '100vh',
    backgroundColor: '#fff',
  },
  header: {
    padding: '20px',
    backgroundColor: '#003366',
    color: '#fff',
    borderBottom: '2px solid #0066cc',
  },
  appTitle: {
    margin: '0 0 5px 0',
    fontSize: '24px',
    fontWeight: 'bold',
  },
  appSubtitle: {
    margin: '0',
    fontSize: '13px',
    opacity: 0.8,
  },
  mainContent: {
    display: 'flex',
    flex: 1,
    overflow: 'hidden',
  },
  leftPanel: {
    width: '40%',
    borderRight: '1px solid #ddd',
    overflowY: 'auto',
  },
  rightPanel: {
    width: '60%',
    display: 'flex',
    flexDirection: 'column',
    backgroundColor: '#fff',
  },
  hcpSelector: {
    display: 'flex',
    gap: '10px',
    padding: '15px',
    borderBottom: '1px solid #ddd',
    backgroundColor: '#f9f9f9',
    alignItems: 'center',
    flexWrap: 'wrap',
  },
  selectorLabel: {
    fontSize: '13px',
    fontWeight: 'bold',
    color: '#333',
  },
  select: {
    padding: '8px',
    fontSize: '13px',
    borderRadius: '4px',
    border: '1px solid #ddd',
    flex: 1,
    minWidth: '200px',
  },
  newHcpBtn: {
    padding: '8px 12px',
    fontSize: '12px',
    fontWeight: 'bold',
    borderRadius: '4px',
    border: '1px solid #0066cc',
    backgroundColor: '#f0f8ff',
    color: '#0066cc',
    cursor: 'pointer',
  },
  newHcpForm: {
    padding: '15px',
    backgroundColor: '#f0f8ff',
    borderBottom: '1px solid #0066cc',
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
    gap: '10px',
    alignItems: 'start',
  },
  input: {
    padding: '8px',
    fontSize: '12px',
    borderRadius: '4px',
    border: '1px solid #ddd',
  },
  submitBtn: {
    padding: '8px 15px',
    fontSize: '12px',
    fontWeight: 'bold',
    borderRadius: '4px',
    border: 'none',
    backgroundColor: '#0066cc',
    color: '#fff',
    cursor: 'pointer',
    gridColumn: 'span 1',
  },
};

export default App;
