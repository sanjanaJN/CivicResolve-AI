import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Bell, LogOut, MapPin, ShieldCheck, UserCircle, Wrench } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import { NotificationItem } from '../types';

export const Navbar: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [notifs, setNotifs] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);
  const [openNotifs, setOpenNotifs] = useState(false);

  const loadNotifications = async () => {
    if (!user) return;
    try {
      const res = await apiRequest<{ items: NotificationItem[]; unread_count: number }>(
        '/api/notifications'
      );
      setNotifs(res.items);
      setUnread(res.unread_count);
    } catch {
      // ignore transient
    }
  };

  useEffect(() => {
    loadNotifications();
  }, [user, location.pathname]);

  const markAllRead = async () => {
    await apiRequest('/api/notifications/read-all', { method: 'POST' });
    setUnread(0);
    setNotifs((prev) => prev.map((n) => ({ ...n, is_read: true })));
  };

  const isAdminTheme = location.pathname.startsWith('/admin');

  return (
    <header
      className={`sticky top-0 z-50 border-b transition-colors ${
        isAdminTheme
          ? 'bg-teal-deep text-sand-ivory border-teal-primary/40'
          : 'bg-sand-ivory/95 backdrop-blur-md text-civic-text border-sand-base/60'
      }`}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
        <Link to="/" className="flex items-center gap-2.5 group">
          <div
            className={`w-9 h-9 rounded-xl flex items-center justify-center font-bold text-sm shadow-sm ${
              isAdminTheme
                ? 'bg-sand-base text-teal-deep'
                : 'bg-teal-deep text-sand-ivory'
            }`}
          >
            CR
          </div>
          <div>
            <span className="font-bold text-base tracking-tight block leading-none">
              CivicResolve <span className={isAdminTheme ? 'text-sand-base' : 'text-teal-primary'}>AI</span>
            </span>
            <span
              className={`text-[10px] tracking-wider uppercase ${
                isAdminTheme ? 'text-sand-light/80' : 'text-civic-muted'
              }`}
            >
              Bengaluru Civic Intelligence
            </span>
          </div>
        </Link>

        <nav className="hidden md:flex items-center gap-1 text-sm font-medium">
          <Link
            to="/transparency"
            className={`px-3 py-1.5 rounded-lg transition ${
              location.pathname === '/transparency'
                ? isAdminTheme
                  ? 'bg-white/15'
                  : 'bg-sand-light text-teal-deep font-semibold'
                : 'hover:opacity-80'
            }`}
          >
            Public Transparency
          </Link>
          {(!user || user.role === 'citizen') && (
            <Link
              to="/citizen"
              className={`px-3 py-1.5 rounded-lg transition inline-flex items-center gap-1.5 ${
                location.pathname === '/citizen'
                  ? 'bg-teal-primary text-white font-semibold'
                  : 'hover:opacity-80'
              }`}
            >
              <MapPin className="w-3.5 h-3.5" /> Citizen Portal
            </Link>
          )}
          {(!user || user.role === 'admin') && (
            <Link
              to="/admin"
              className={`px-3 py-1.5 rounded-lg transition inline-flex items-center gap-1.5 ${
                location.pathname === '/admin'
                  ? isAdminTheme
                    ? 'bg-sand-base text-teal-deep font-semibold'
                    : 'bg-teal-deep text-sand-ivory font-semibold'
                  : 'hover:opacity-80'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" /> Admin Command
            </Link>
          )}
          {(!user || user.role === 'worker') && (
            <Link
              to="/worker"
              className={`px-3 py-1.5 rounded-lg transition inline-flex items-center gap-1.5 ${
                location.pathname === '/worker'
                  ? 'bg-sand-dark text-white font-semibold'
                  : 'hover:opacity-80'
              }`}
            >
              <Wrench className="w-3.5 h-3.5" /> Field Ops
            </Link>
          )}
        </nav>

        <div className="flex items-center gap-2.5">
          {user ? (
            <>
              <div className="relative">
                <button
                  onClick={() => setOpenNotifs(!openNotifs)}
                  className={`relative p-2 rounded-xl border transition ${
                    isAdminTheme
                      ? 'border-white/20 hover:bg-white/10'
                      : 'border-sand-base bg-white hover:bg-sand-warm'
                  }`}
                  aria-label="Notifications"
                >
                  <Bell className="w-4 h-4" />
                  {unread > 0 && (
                    <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-civic-terracotta text-white text-[10px] font-bold flex items-center justify-center">
                      {unread}
                    </span>
                  )}
                </button>
                {openNotifs && (
                  <div className="absolute right-0 mt-2 w-80 bg-white text-civic-text rounded-2xl shadow-xl border border-sand-base p-3 z-50">
                    <div className="flex items-center justify-between pb-2 border-b border-sand-light">
                      <span className="text-xs font-bold uppercase text-teal-deep">Notifications</span>
                      {unread > 0 && (
                        <button
                          onClick={markAllRead}
                          className="text-[11px] font-semibold text-teal-primary hover:underline"
                        >
                          Mark all read
                        </button>
                      )}
                    </div>
                    <div className="max-h-72 overflow-y-auto divide-y divide-sand-light mt-1">
                      {notifs.length === 0 ? (
                        <p className="text-xs text-civic-muted py-4 text-center">No notifications yet.</p>
                      ) : (
                        notifs.map((n) => (
                          <div
                            key={n.id}
                            className={`py-2.5 px-1 text-xs ${n.is_read ? 'opacity-70' : 'font-medium'}`}
                          >
                            <p className="text-teal-deep font-semibold">{n.title}</p>
                            <p className="text-civic-muted mt-0.5">{n.message}</p>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </div>

              <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 rounded-xl bg-black/5 border border-sand-base/40">
                <UserCircle className="w-4 h-4 text-teal-primary" />
                <div className="text-left leading-tight">
                  <div className="text-xs font-semibold truncate max-w-[130px]">{user.full_name}</div>
                  <div className="text-[10px] uppercase opacity-75">{user.role}</div>
                </div>
              </div>

              <button
                onClick={() => {
                  logout();
                  navigate('/auth');
                }}
                className={`p-2 rounded-xl border text-xs font-semibold inline-flex items-center gap-1 transition ${
                  isAdminTheme
                    ? 'border-white/20 hover:bg-white/10'
                    : 'border-sand-base bg-white hover:bg-sand-warm'
                }`}
                title="Sign out"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </>
          ) : (
            <Link
              to="/auth"
              className="px-4 py-2 rounded-xl bg-teal-deep text-sand-ivory text-xs font-semibold hover:bg-teal-primary transition shadow-sm"
            >
              Sign In / Register
            </Link>
          )}
        </div>
      </div>
    </header>
  );
};
