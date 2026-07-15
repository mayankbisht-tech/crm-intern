import React from 'react';
import { useSelector } from 'react-redux';

// ── Sentiment badge ──────────────────────────────────────────────────────────
const SENTIMENT_COLORS = {
  positive: { bg: '#e8f5e9', text: '#2e7d32', border: '#a5d6a7' },
  neutral:  { bg: '#f5f5f5', text: '#616161', border: '#bdbdbd' },
  negative: { bg: '#ffebee', text: '#c62828', border: '#ef9a9a' },
};

function SentimentBadge({ value }) {
  const c = SENTIMENT_COLORS[value] || SENTIMENT_COLORS.neutral;
  return (
    <span style={{
      display: 'inline-block',
      padding: '3px 10px',
      borderRadius: '12px',
      fontSize: '12px',
      fontWeight: '600',
      letterSpacing: '0.3px',
      backgroundColor: c.bg,
      color: c.text,
      border: `1px solid ${c.border}`,
      textTransform: 'capitalize',
    }}>
      {value || 'neutral'}
    </span>
  );
}

// ── Generic grid field ───────────────────────────────────────────────────────
function Field({ label, children, span2 = false }) {
  return (
    <div style={{ gridColumn: span2 ? '1 / -1' : undefined }}>
      <div style={s.label}>{label}</div>
      <div style={s.value}>{children || <span style={s.dash}>—</span>}</div>
    </div>
  );
}

// ── Section wrapper ──────────────────────────────────────────────────────────
function Section({ title, accent = '#0066cc', children }) {
  return (
    <section style={{ ...s.section, borderTop: `3px solid ${accent}` }}>
      <div style={s.sectionTitle}>{title}</div>
      {children}
    </section>
  );
}

// ── Main component ───────────────────────────────────────────────────────────
export function HCPForm() {
  const { hcp, currentInteraction, complianceFlags, followUps } =
    useSelector(state => state.formState);

  return (
    <div style={s.container}>
      <div style={s.header}>
        <span style={s.headerTitle}>HCP Profile &amp; Engagement</span>
        <span style={s.headerBadge}>Read-only · Agent-driven</span>
      </div>

      {/* ── HCP Profile ── */}
      <Section title="HCP Profile" accent="#0066cc">
        {hcp ? (
          <div style={s.grid}>
            <Field label="Name" span2>{hcp.name}</Field>
            <Field label="Specialty">{hcp.specialty}</Field>
            <Field label="License Status">
              <span style={{
                ...s.statusPill,
                backgroundColor: hcp.license_status === 'active' ? '#e8f5e9' : '#ffebee',
                color: hcp.license_status === 'active' ? '#2e7d32' : '#c62828',
              }}>
                {hcp.license_status}
              </span>
            </Field>
            <Field label="License #">{hcp.license_number}</Field>
            <Field label="Organization">{hcp.organization}</Field>
            <Field label="Email">{hcp.email}</Field>
            <Field label="Phone">{hcp.phone}</Field>
          </div>
        ) : (
          <p style={s.empty}>No HCP selected</p>
        )}
      </Section>

      {/* ── Current Interaction ── */}
      <Section title="Current Interaction" accent="#7b1fa2">
        {currentInteraction ? (
          <div style={s.grid}>
            <Field label="Type">
              <span style={s.typePill}>{currentInteraction.interaction_type}</span>
            </Field>
            <Field label="Date">
              {new Date(currentInteraction.date).toLocaleString()}
            </Field>
            <Field label="Sentiment" span2>
              <SentimentBadge value={currentInteraction.sentiment} />
            </Field>
            <Field label="Discussion Points" span2>
              {currentInteraction.key_discussion_points}
            </Field>
            <Field label="Materials Shared" span2>
              {currentInteraction.materials_shared?.length > 0
                ? <div style={s.chipRow}>
                    {currentInteraction.materials_shared.map((m, i) => (
                      <span key={i} style={s.chip}>{m}</span>
                    ))}
                  </div>
                : 'None'}
            </Field>
            <Field label="Samples Provided" span2>
              {currentInteraction.samples_provided?.length > 0
                ? <div style={s.chipRow}>
                    {currentInteraction.samples_provided.map((sp, i) => {
                      // Backend (agent.py) always returns samples as
                      // {"item": "<product name>", "quantity": <n>}.
                      // Support name/qty too in case older records used those keys.
                      const label = typeof sp === 'object'
                        ? `${sp.item || sp.name || 'Sample'}${(sp.quantity ?? sp.qty) ? ` ×${sp.quantity ?? sp.qty}` : ''}`
                        : String(sp);
                      return <span key={i} style={{ ...s.chip, backgroundColor: '#e3f2fd', color: '#0d47a1' }}>{label}</span>;
                    })}
                  </div>
                : 'None'}
            </Field>
          </div>
        ) : (
          <p style={s.empty}>No interaction logged yet</p>
        )}
      </Section>

      {/* ── Compliance Flags ── */}
      <Section title="Compliance Flags" accent="#d32f2f">
        {complianceFlags?.length > 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {complianceFlags.map(flag => {
              const colors = {
                critical: { bg: '#ffebee', border: '#d32f2f', text: '#b71c1c' },
                warning:  { bg: '#fff3e0', border: '#f57c00', text: '#e65100' },
                info:     { bg: '#e3f2fd', border: '#1976d2', text: '#0d47a1' },
              }[flag.severity] || { bg: '#fff3e0', border: '#f57c00', text: '#e65100' };
              return (
                <div key={flag.id} style={{
                  padding: '10px 12px',
                  borderRadius: '6px',
                  borderLeft: `4px solid ${colors.border}`,
                  backgroundColor: colors.bg,
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: '600', fontSize: '13px', color: colors.text }}>
                      {flag.flag_type.replace(/_/g, ' ')}
                    </span>
                    <span style={{
                      fontSize: '11px', fontWeight: '600', padding: '2px 8px',
                      borderRadius: '10px', backgroundColor: colors.border, color: '#fff',
                      textTransform: 'uppercase',
                    }}>
                      {flag.severity}
                    </span>
                  </div>
                  <p style={{ margin: '5px 0 0', fontSize: '12px', color: '#555' }}>{flag.reason}</p>
                </div>
              );
            })}
          </div>
        ) : (
          <p style={s.empty}>✓ No compliance issues</p>
        )}
      </Section>

      {/* ── Follow-ups ── */}
      <Section title="Pending Follow-ups" accent="#f57c00">
        {followUps?.length > 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {followUps.map(fu => (
              <div key={fu.id} style={s.followUp}>
                <span style={{ fontWeight: '600', fontSize: '13px' }}>{fu.action}</span>
                <span style={s.dueDate}>
                  Due {new Date(fu.due_date).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })}
                </span>
              </div>
            ))}
          </div>
        ) : (
          <p style={s.empty}>No pending follow-ups</p>
        )}
      </Section>
    </div>
  );
}

// ── Styles ───────────────────────────────────────────────────────────────────
const s = {
  container: {
    padding: '16px',
    backgroundColor: '#f4f6f9',
    overflowY: 'auto',
    height: '100%',
    boxSizing: 'border-box',
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: '16px',
  },
  headerTitle: {
    fontSize: '16px',
    fontWeight: '700',
    color: '#1a1a2e',
  },
  headerBadge: {
    fontSize: '11px',
    color: '#888',
    backgroundColor: '#e0e0e0',
    padding: '3px 8px',
    borderRadius: '10px',
  },
  section: {
    backgroundColor: '#fff',
    borderRadius: '8px',
    padding: '14px',
    marginBottom: '14px',
    boxShadow: '0 1px 3px rgba(0,0,0,0.06)',
  },
  sectionTitle: {
    fontSize: '11px',
    fontWeight: '700',
    color: '#888',
    textTransform: 'uppercase',
    letterSpacing: '0.8px',
    marginBottom: '12px',
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: '10px 16px',
  },
  label: {
    fontSize: '10px',
    fontWeight: '700',
    color: '#aaa',
    textTransform: 'uppercase',
    letterSpacing: '0.5px',
    marginBottom: '3px',
  },
  value: {
    fontSize: '13px',
    color: '#222',
    lineHeight: '1.4',
  },
  dash: {
    color: '#ccc',
  },
  statusPill: {
    display: 'inline-block',
    padding: '2px 10px',
    borderRadius: '10px',
    fontSize: '12px',
    fontWeight: '600',
    textTransform: 'capitalize',
  },
  typePill: {
    display: 'inline-block',
    padding: '2px 10px',
    borderRadius: '10px',
    fontSize: '12px',
    fontWeight: '600',
    backgroundColor: '#ede7f6',
    color: '#4527a0',
    textTransform: 'capitalize',
  },
  chipRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: '6px',
    marginTop: '2px',
  },
  chip: {
    display: 'inline-block',
    padding: '3px 10px',
    borderRadius: '12px',
    fontSize: '12px',
    backgroundColor: '#f3e5f5',
    color: '#6a1b9a',
    fontWeight: '500',
  },
  followUp: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '10px 12px',
    borderRadius: '6px',
    backgroundColor: '#fff8e1',
    borderLeft: '4px solid #f57c00',
  },
  dueDate: {
    fontSize: '11px',
    color: '#f57c00',
    fontWeight: '600',
    whiteSpace: 'nowrap',
  },
  empty: {
    fontSize: '13px',
    color: '#bbb',
    fontStyle: 'italic',
    margin: 0,
  },
};