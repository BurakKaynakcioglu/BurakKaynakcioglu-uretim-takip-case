import type { ReactElement } from "react";
import { useQuery } from "@tanstack/react-query";
import { Box, Paper, Stack, Typography } from "@mui/material";
import Grid from "@mui/material/Grid2";
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { getMetrics } from "../api/client";
import { SHIFT_LABEL } from "../theme";

export default function DashboardPage() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["metrics", {}],
    queryFn: () => getMetrics({}),
  });

  if (isLoading) return <Typography>Yükleniyor…</Typography>;
  if (error || !data)
    return <Typography color="error">Veri yok — önce CSV import edin.</Typography>;

  const k = data.kpis;
  return (
    <Stack spacing={3}>
      <Typography variant="h5" fontWeight={700}>Üretim Dashboard</Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mt: -2 }}>
        Reddedilen (bozuk metrikli) kayıtlar hariç tutulmuştur.
      </Typography>

      <Grid container spacing={2}>
        <Kpi title="Ortalama OEE" value={`${k.avg_oee}%`} />
        <Kpi title="Toplam Üretim" value={k.total_production.toLocaleString("tr-TR")} />
        <Kpi title="Toplam Fire" value={k.total_scrap.toLocaleString("tr-TR")}
             sub={`fire oranı %${k.scrap_rate}`} />
        <Kpi title="Toplam Duruş" value={`${Math.round(k.total_downtime).toLocaleString("tr-TR")} dk`} />
      </Grid>

      <Grid container spacing={2}>
        <ChartCard title="OEE Trendi (günlük)">
          <LineChart data={data.oee_trend}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="date" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 120]} />
            <Tooltip />
            <Line type="monotone" dataKey="oee" stroke="#c8102e" strokeWidth={2} dot={false} />
          </LineChart>
        </ChartCard>

        <ChartCard title="Vardiya Bazlı OEE">
          <BarChart data={data.shift_compare.map((s: any) => ({ ...s, name: SHIFT_LABEL[s.shift] }))}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="name" tick={{ fontSize: 11 }} />
            <YAxis domain={[0, 120]} />
            <Tooltip />
            <Bar dataKey="oee" fill="#1a1a2e" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ChartCard>

        <ChartCard title="İstasyon Bazlı OEE Sıralaması">
          <BarChart data={data.station_rank} layout="vertical" margin={{ left: 30 }}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis type="number" domain={[0, 120]} />
            <YAxis type="category" dataKey="station" width={90} tick={{ fontSize: 11 }} />
            <Tooltip />
            <Bar dataKey="oee" radius={[0, 4, 4, 0]}>
              {data.station_rank.map((_: any, i: number) => (
                <Cell key={i} fill={i === 0 ? "#2e7d32" : "#1a1a2e"} />
              ))}
            </Bar>
          </BarChart>
        </ChartCard>

        <ChartCard title="Kalite (Q) Dağılımı">
          <BarChart data={data.quality_distribution}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="bucket" tick={{ fontSize: 10 }} />
            <YAxis />
            <Tooltip />
            <Bar dataKey="count" fill="#c8860a" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ChartCard>
      </Grid>
    </Stack>
  );
}

function Kpi({ title, value, sub }: { title: string; value: string; sub?: string }) {
  return (
    <Grid size={{ xs: 12, sm: 6, md: 3 }}>
      <Paper sx={{ p: 2.5 }}>
        <Typography variant="overline" color="text.secondary">{title}</Typography>
        <Typography variant="h4" fontWeight={700}>{value}</Typography>
        {sub && <Typography variant="caption" color="text.secondary">{sub}</Typography>}
      </Paper>
    </Grid>
  );
}

function ChartCard({ title, children }: { title: string; children: ReactElement }) {
  return (
    <Grid size={{ xs: 12, md: 6 }}>
      <Paper sx={{ p: 2 }}>
        <Typography variant="subtitle1" fontWeight={700} gutterBottom>{title}</Typography>
        <Box sx={{ height: 280 }}>
          <ResponsiveContainer width="100%" height="100%">
            {children}
          </ResponsiveContainer>
        </Box>
      </Paper>
    </Grid>
  );
}
