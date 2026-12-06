import React from 'react';
import { useMatch } from 'react-router-dom';

const version = process.env.REACT_APP_VERSION || '0.1.0';
const release = process.env.REACT_APP_RELEASE_ID;
const versionLabel = `v${version} · ${release ? release.split('-').pop() : 'local'}`;

const Header = () => {
  const isAdminPage = useMatch('/admin');

  return (
    <div style={{
      backgroundColor: '#007DCE',
      color: 'white',
      padding: '1rem 2rem',
      fontSize: '1.25rem',
      boxShadow: '0 2px 8px rgba(0, 0, 0, 0.2)',
      position: 'sticky',
      top: 0,
      zIndex: 1000,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'space-between',
      gap: '0.75rem',
    }}>
      <span>Perspectives and Participation Study</span>
      {isAdminPage && (
        <small
          title={release ? `Release ${release}` : 'Local build'}
          style={{ fontSize: '0.6875rem', fontVariantNumeric: 'tabular-nums', flexShrink: 0 }}
        >
          {versionLabel}
        </small>
      )}
    </div>
  );
};

export default Header;
