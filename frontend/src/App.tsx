import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Navbar } from './components/Navbar';
import { AuthProvider } from './context/AuthContext';
import { AdminDashboard } from './pages/AdminDashboard';
import { AuthPage } from './pages/AuthPage';
import { CitizenDashboard } from './pages/CitizenDashboard';
import { LandingPage } from './pages/LandingPage';
import { PublicTrackPage } from './pages/PublicTrackPage';
import { PublicTransparencyPage } from './pages/PublicTransparencyPage';
import { WorkerDashboard } from './pages/WorkerDashboard';

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <BrowserRouter>
        <div className="min-h-screen flex flex-col bg-sand-ivory">
          <Navbar />
          <main className="flex-1">
            <Routes>
              <Route path="/" element={<LandingPage />} />
              <Route path="/auth" element={<AuthPage />} />
              <Route path="/transparency" element={<PublicTransparencyPage />} />
              <Route path="/track/:id" element={<PublicTrackPage />} />
              <Route path="/citizen" element={<CitizenDashboard />} />
              <Route path="/admin" element={<AdminDashboard />} />
              <Route path="/worker" element={<WorkerDashboard />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </main>
          <footer className="bg-teal-deep text-sand-light/80 text-xs py-5 px-4 border-t border-teal-primary/30">
            <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
              <span>
                <strong className="text-sand-ivory">CivicResolve AI</strong> — Bengaluru Civic Intelligence &amp; Resolution Platform
              </span>
              <span>
                Demonstration CV &amp; Geospatial datasets clearly labeled · Real Vision APIs pluggable via .env
              </span>
            </div>
          </footer>
        </div>
      </BrowserRouter>
    </AuthProvider>
  );
};

export default App;
