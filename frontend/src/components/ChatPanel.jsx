import React, { useState, useRef, useEffect } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import { api } from '../api';

// ── Tool debug badge colours ──────────────────────────────────────────────────
const TOOL_COLORS = {
  log_interaction:            { bg: '#e8f5e9', text: '#2e7d32', border: '#a5d6a7' },
  edit_interaction:           { bg: '#e3f2fd', text: '#1565c0', border: '#90caf9' },
  search_interaction_history: { bg: '#f3e5f5', text: '#6a1b9a', border: '#ce93d8' },
  schedule_follow_up:         { bg: '#fff3e0', text: '#e65100', border: '#ffcc80' },
  flag_compliance:            { bg: '#ffebee', text: '#b71c1c', border: '#ef9a9a' },
  update_hcp:                 { bg: '#e0f7fa', text: '#006064', border: '#80deea' },
  none:                       { bg: '#f5f5f5', text: '#757575', border: '#e0e0e0' },
};

function ToolsExecuted({ tools }) {
  const [open, setOpen] = useState(false);
  if (!tools || tools.length === 0) return null;

  // Filter out "none" from display
  const visible = tools.filter(t => t.tool !== 'none');
  if (visible.length === 0) return null;

  return (
    <div style={{ marginTop: '6px', maxWidth: '85%' }}>
      <button
        onClick={() => setOpen(o => !o)}
        style={{
          background: 'none', border: 'none', cursor: 'pointer',
          fontSize: '11px', color: '#999', padding: '0',
          display: 'flex', alignItems: 'center', gap: '4px',
        }}
      >
        <span style={{ fontSize: '10px' }}>{open ? '▼' : '▶'}</span>
        {open ? 'Hide' : 'Show'} tools executed ({visible.length})
      </button>
      {open && (
        <div style={{
          marginTop: '6px', display: 'flex', flexDirection: 'column', gap: '4px',
        }}>
          {visible.map((t, i) => {
            const c = TOOL_COLORS[t.tool] || TOOL_COLORS.none;
            const details = Object.entries(t)
              .filter(([k]) => !['tool', 'status'].includes(k))
              .map(([k, v]) => `${k}: ${JSON.stringify(v)}`)
              .join(' · ');
            return (
              <div key={i} style={{
                padding: '5px 10px',
                borderRadius: '6px',
                backgroundColor: c.bg,
                border: `1px solid ${c.border}`,
                fontSize: '11px',
              }}>
                <span style={{ fontWeight: '700', color: c.text }}>{t.tool}</span>
                <span style={{
                  marginLeft: '8px',
                  padding: '1px 6px',
                  borderRadius: '8px',
                  backgroundColor: t.status === 'error' ? '#d32f2f' : c.border,
                  color: t.status === 'error' ? '#fff' : c.text,
                  fontSize: '10px',
                  fontWeight: '600',
                }}>
                  {t.status || 'success'}
                </span>
                {details && (
                  <span style={{ marginLeft: '8px', color: '#666' }}>{details}</span>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function ChatPanel() {
  const dispatch = useDispatch();
  const hcpId = useSelector(state => state.hcpId);
  const chatHistory = useSelector(state => state.chatHistory);
  const loading = useSelector(state => state.loading);
  const [input, setInput] = useState('');
  const messagesEndRef = useRef(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [chatHistory]);

  const handleSendMessage = async (e) => {
    e.preventDefault();
    if (!input.trim() || !hcpId || loading) return;

    dispatch({ type: 'ADD_CHAT_MESSAGE', payload: { role: 'user', content: input } });
    setInput('');
    dispatch({ type: 'SET_LOADING', payload: true });
    dispatch({ type: 'SET_ERROR', payload: null });

    try {
      const result = await api.sendChat(hcpId, input);

      dispatch({
        type: 'ADD_CHAT_MESSAGE',
        payload: {
          role: 'assistant',
          content: result.agent_message,
          tools_executed: result.tools_executed || [],
        },
      });

      const formState = result.form_state;
      dispatch({
        type: 'UPDATE_FORM_STATE',
        payload: {
          hcp: formState.hcp,
          currentInteraction: formState.current_interaction,
          complianceFlags: formState.compliance_flags || [],
          followUps: formState.follow_ups || [],
        },
      });
    } catch (error) {
      dispatch({ type: 'SET_ERROR', payload: error.message });
      dispatch({
        type: 'ADD_CHAT_MESSAGE',
        payload: { role: 'assistant', content: `Error: ${error.message}` },
      });
    } finally {
      dispatch({ type: 'SET_LOADING', payload: false });
    }
  };

  return (
    <div style={styles.container}>
      <div style={styles.header}>
        <h2 style={styles.title}>Chat with Agent</h2>
        <p style={styles.subtitle}>
          {hcpId ? `HCP ID: ${hcpId}` : 'Select an HCP to start'}
        </p>
      </div>

      <div style={styles.messagesContainer}>
        {chatHistory.length === 0 && (
          <div style={styles.emptyState}>
            <p>No messages yet. Start by describing an interaction.</p>
            <p style={styles.exampleText}>
              Example: "Met Dr. Johnson today, discussed our diabetes drug, gave her a brochure."
            </p>
          </div>
        )}

        {chatHistory.map((msg, idx) => (
          <div key={idx} style={styles.message(msg.role)}>
            <div style={styles.messageRole}>{msg.role === 'user' ? 'You' : 'Agent'}</div>
            <div style={{
              maxWidth: '85%',
              padding: '10px 15px',
              borderRadius: '8px',
              fontSize: '13px',
              lineHeight: '1.4',
              wordWrap: 'break-word',
              backgroundColor: msg.role === 'user' ? '#0066cc' : '#e8e8e8',
              color: msg.role === 'user' ? '#fff' : '#333',
            }}>
              {msg.content}
            </div>
            {msg.role === 'assistant' && (
              <ToolsExecuted tools={msg.tools_executed} />
            )}
          </div>
        ))}
        <div ref={messagesEndRef} />
      </div>

      <form onSubmit={handleSendMessage} style={styles.inputArea}>
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={hcpId ? 'Describe the interaction...' : 'Select an HCP first...'}
          disabled={!hcpId || loading}
          style={styles.textarea}
          rows="3"
        />
        <button
          type="submit"
          disabled={!hcpId || loading || !input.trim()}
          style={{
            ...styles.button,
            backgroundColor: (!hcpId || loading || !input.trim()) ? '#ccc' : '#0066cc',
            cursor: (!hcpId || loading || !input.trim()) ? 'not-allowed' : 'pointer',
          }}
        >
          {loading ? 'Processing...' : 'Send'}
        </button>
      </form>
    </div>
  );
}

const styles = {
  container: {
    display: 'flex',
    flexDirection: 'column',
    height: '100%',
    backgroundColor: '#fff',
  },
  header: {
    padding: '15px 20px',
    borderBottom: '1px solid #ddd',
    backgroundColor: '#f5f5f5',
  },
  title: {
    fontSize: '18px',
    fontWeight: 'bold',
    margin: '0 0 5px 0',
    color: '#333',
  },
  subtitle: {
    fontSize: '12px',
    color: '#999',
    margin: '0',
  },
  messagesContainer: {
    flex: 1,
    overflowY: 'auto',
    padding: '15px',
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
  },
  emptyState: {
    textAlign: 'center',
    color: '#999',
    padding: '30px 20px',
  },
  exampleText: {
    fontSize: '12px',
    marginTop: '10px',
    fontStyle: 'italic',
    color: '#bbb',
  },
  message: (role) => ({
    display: 'flex',
    flexDirection: 'column',
    alignItems: role === 'user' ? 'flex-end' : 'flex-start',
    gap: '4px',
  }),
  messageRole: {
    fontSize: '11px',
    fontWeight: 'bold',
    color: '#777',
    textTransform: 'uppercase',
  },
  inputArea: {
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
    padding: '15px',
    borderTop: '1px solid #ddd',
    backgroundColor: '#fafafa',
  },
  textarea: {
    padding: '10px',
    fontSize: '13px',
    borderRadius: '6px',
    border: '1px solid #ddd',
    fontFamily: 'inherit',
    resize: 'vertical',
  },
  button: {
    padding: '10px 20px',
    fontSize: '13px',
    fontWeight: 'bold',
    borderRadius: '6px',
    border: 'none',
    color: '#fff',
  },
};
