import { NavLink, Route, Routes, Link } from 'react-router-dom'
import { useAuth } from './auth'
import AssetDetail from './pages/AssetDetail'
import Browse from './pages/Browse'
import { CommunityPage, Communities } from './pages/Communities'
import Dashboard from './pages/Dashboard'
import Home from './pages/Home'
import Login from './pages/Login'
import { About, AuditLog, MyRequests } from './pages/Other'

export default function App() {
  const { user, logout } = useAuth()
  const steward = user && (user.role === 'steward' || user.role === 'admin')
  return (
    <>
      <div className="banner">
        Demonstration: records are real catalogue metadata; communities, labels, rules and people are illustrative. See <Link to="/about">About</Link>.
      </div>
      <header className="topbar">
        <div className="topbar-in">
          <Link to="/" className="brand"><img src="/favicon.svg" width="26" height="26" alt="" />Adivasi Heritage Repository</Link>
          <nav className="nav" aria-label="Main">
            <NavLink to="/browse">Browse</NavLink>
            <NavLink to="/communities">Communities</NavLink>
            <NavLink to="/about">TK Labels</NavLink>
            {user && <NavLink to="/my-requests">My requests</NavLink>}
            {steward && <NavLink to="/steward">Steward desk</NavLink>}
            {steward && <NavLink to="/audit">Audit</NavLink>}
          </nav>
          <div className="who">
            {user ? (
              <>
                <span>{user.display_name}</span>
                <button onClick={logout}>Log out</button>
              </>
            ) : (
              <Link className="btn" to="/login" style={{ color: 'inherit' }}>Log in</Link>
            )}
          </div>
        </div>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/browse" element={<Browse />} />
          <Route path="/assets/:id" element={<AssetDetail />} />
          <Route path="/communities" element={<Communities />} />
          <Route path="/communities/:id" element={<CommunityPage />} />
          <Route path="/about" element={<About />} />
          <Route path="/login" element={<Login />} />
          <Route path="/my-requests" element={<MyRequests />} />
          <Route path="/steward" element={<Dashboard />} />
          <Route path="/audit" element={<AuditLog />} />
          <Route path="*" element={<p>Page not found. <Link to="/">Go home</Link></p>} />
        </Routes>
      </main>
    </>
  )
}
