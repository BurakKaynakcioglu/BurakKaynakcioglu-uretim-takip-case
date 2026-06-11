import { AppBar, Box, Container, Tab, Tabs, Toolbar, Typography } from "@mui/material";
import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import DashboardIcon from "@mui/icons-material/Dashboard";
import FilterAltIcon from "@mui/icons-material/FilterAlt";
import RuleIcon from "@mui/icons-material/Rule";
import SendIcon from "@mui/icons-material/Send";

import ImportPage from "./pages/ImportPage";
import DashboardPage from "./pages/DashboardPage";
import FilterPage from "./pages/FilterPage";
import ValidationPage from "./pages/ValidationPage";
import SubmitPage from "./pages/SubmitPage";

const NAV = [
  { to: "/import", label: "İçe Aktar", icon: <UploadFileIcon /> },
  { to: "/dashboard", label: "Dashboard", icon: <DashboardIcon /> },
  { to: "/filter", label: "Filtre & Sorgu", icon: <FilterAltIcon /> },
  { to: "/validation", label: "Validasyon", icon: <RuleIcon /> },
  { to: "/submit", label: "API Gönderim", icon: <SendIcon /> },
];

export default function App() {
  const { pathname } = useLocation();
  const current = NAV.find((n) => pathname.startsWith(n.to))?.to ?? "/import";

  return (
    <Box sx={{ minHeight: "100vh" }}>
      <AppBar position="sticky" elevation={1}>
        <Toolbar variant="dense">
          <Typography variant="h6" sx={{ fontWeight: 700, letterSpacing: 1 }}>
            MAGNA
          </Typography>
          <Typography variant="body2" sx={{ ml: 1.5, opacity: 0.8 }}>
            Üretim Performans Takip
          </Typography>
          <Box sx={{ flexGrow: 1 }} />
          <Tabs
            value={current}
            textColor="inherit"
            slotProps={{ indicator: { style: { backgroundColor: "#c8102e", height: 3 } } }}
          >
            {NAV.map((n) => (
              <Tab
                key={n.to}
                value={n.to}
                label={n.label}
                icon={n.icon}
                iconPosition="start"
                component={Link}
                to={n.to}
                sx={{ minHeight: 48 }}
              />
            ))}
          </Tabs>
        </Toolbar>
      </AppBar>

      <Container maxWidth="xl" sx={{ py: 3 }}>
        <Routes>
          <Route path="/" element={<Navigate to="/import" replace />} />
          <Route path="/import" element={<ImportPage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/filter" element={<FilterPage />} />
          <Route path="/validation" element={<ValidationPage />} />
          <Route path="/submit" element={<SubmitPage />} />
        </Routes>
      </Container>
    </Box>
  );
}
