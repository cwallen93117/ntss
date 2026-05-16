import { BrowserRouter, Routes, Route } from 'react-router-dom';
import { Home } from './routes/Home';
import { PilotDetail } from './routes/PilotDetail';
import { PilotsList } from './routes/PilotsList';
import { CompetitionDetail } from './routes/CompetitionDetail';
import { CompetitionsList } from './routes/CompetitionsList';
import { OrganizerSubmit } from './routes/OrganizerSubmit';
import { Login } from './routes/Login';
import { GliderClassProvider } from './lib/glider-class';
import { AuthProvider, RequireRole } from './lib/auth';

export function App() {
  return (
    <AuthProvider>
      <GliderClassProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/pilots" element={<PilotsList />} />
            <Route path="/pilot/:id" element={<PilotDetail />} />
            <Route path="/competitions" element={<CompetitionsList />} />
            <Route path="/comp/:id" element={<CompetitionDetail />} />
            <Route path="/login" element={<Login />} />
            <Route
              path="/submit"
              element={
                <RequireRole role="organizer">
                  <OrganizerSubmit />
                </RequireRole>
              }
            />
          </Routes>
        </BrowserRouter>
      </GliderClassProvider>
    </AuthProvider>
  );
}
