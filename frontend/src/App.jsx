import { NavLink, Navigate, Route, Routes } from 'react-router-dom';
import DetectionPage from './pages/DetectionPage.jsx';
import HistoryPage from './pages/HistoryPage.jsx';
import './styles/global.css';

function Sidebar() {
  return (
    <nav className="sidebar" aria-label="Main navigation">
      <div className="brand">
        <span className="brand__mark" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
            <rect x="3" y="3" width="18" height="18" rx="3" />
            <circle cx="12" cy="10" r="2.6" />
            <path d="M7 19c1.2-2.4 3-3.6 5-3.6s3.8 1.2 5 3.6" strokeLinecap="round" />
          </svg>
        </span>
        <span className="brand__text">
          Detecto
          <small>Person detection &amp; counting</small>
        </span>
      </div>

      <NavLink to="/detect" className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
        Detection
      </NavLink>
      <NavLink to="/history" className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
        History
      </NavLink>

      <div className="sidebar__foot">
        <a className="nav-link nav-link--muted" href="/docs" target="_blank" rel="noreferrer">
          API docs
        </a>
      </div>
    </nav>
  );
}

export default function App() {
  return (
    <div className="app-shell">
      <Sidebar />
      <main className="content">
        <Routes>
          <Route path="/" element={<Navigate to="/detect" replace />} />
          <Route path="/detect" element={<DetectionPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="*" element={<Navigate to="/detect" replace />} />
        </Routes>
      </main>
    </div>
  );
}
