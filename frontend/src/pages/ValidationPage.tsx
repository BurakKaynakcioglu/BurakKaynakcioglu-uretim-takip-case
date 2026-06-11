import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  Paper, Stack, TextField, ToggleButton, ToggleButtonGroup, Tooltip,
  Typography,
} from "@mui/material";
import Grid from "@mui/material/Grid2";
import DownloadIcon from "@mui/icons-material/Download";
import { DataGrid, GridColDef } from "@mui/x-data-grid";
import {
  approveRecord, fixRecord, getIssues, getRecordDetail, getValidationSummary,
  rejectRecord,
} from "../api/client";
import { SEVERITY_META } from "../theme";

const SEVERITIES = ["reject", "warn", "fixable", "info"];

export default function ValidationPage() {
  const qc = useQueryClient();
  const [sev, setSev] = useState<string[]>(["reject", "warn", "fixable"]);
  const [openPk, setOpenPk] = useState<number | null>(null);

  const { data: summary } = useQuery({
    queryKey: ["valsummary"], queryFn: getValidationSummary,
  });
  const { data: issues, isFetching } = useQuery({
    queryKey: ["issues", sev],
    queryFn: () => getIssues({ severity: sev, limit: 2000 }),
  });

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["issues"] });
    qc.invalidateQueries({ queryKey: ["valsummary"] });
    qc.invalidateQueries({ queryKey: ["metrics"] });
    qc.invalidateQueries({ queryKey: ["submitunits"] });
  };

  const cols: GridColDef[] = [
    { field: "source_record_id", headerName: "record_id", width: 90 },
    { field: "rule_code", headerName: "Kod", width: 70 },
    {
      field: "severity", headerName: "Şiddet", width: 160,
      renderCell: (p) => {
        const m = SEVERITY_META[p.value] ?? { label: p.value, color: "default" as const };
        return (
          <Stack direction="row" spacing={0.5} alignItems="center" sx={{ height: "100%" }}>
            <Chip size="small" color={m.color} label={m.label} />
            {p.row.is_systemic && <Chip size="small" variant="outlined" label="Sistemik Hata" />}
          </Stack>
        );
      },
    },
    { field: "category", headerName: "Kategori", width: 200 },
    { field: "fields", headerName: "Alan(lar)", width: 160 },
    { field: "message", headerName: "Açıklama", flex: 1, minWidth: 260 },
    { field: "suggested_action", headerName: "Aksiyon", width: 90 },
    { field: "observed_value", headerName: "Gözlenen", width: 130 },
    { field: "suggested_value", headerName: "Önerilen", width: 110 },
  ];

  const systemic = summary?.by_rule.filter((r) => r.is_systemic) ?? [];

  return (
    <Stack spacing={2}>
      <Stack direction="row" alignItems="center" spacing={2}>
        <Typography variant="h5" fontWeight={700}>Veri Validasyon Raporu</Typography>
        <Box flexGrow={1} />
        <Button variant="outlined" startIcon={<DownloadIcon />}
          component="a" href="/api/validation/report.xlsx">
          Raporu İndir (Excel)
        </Button>
      </Stack>

      {summary && (
        <Paper sx={{ p: 2 }}>
          <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap>
            <Stat label="Toplam kayıt" value={summary.total_records} />
            <Stat label="Temiz" value={summary.status_counts.clean ?? 0} color="success.main" />
            <Stat label="Düzeltildi" value={summary.status_counts.fixed ?? 0} color="success.main" />
            <Stat label="Şüpheli" value={summary.status_counts.suspect ?? 0} color="warning.main" />
            <Stat label="Reddedilen" value={summary.status_counts.rejected ?? 0} color="error.main" />
          </Stack>
        </Paper>
      )}

      {systemic.length > 0 && (
        <Alert severity="info">
          <b>Sistemik bulgu:</b>{" "}
          {systemic.map((r) => `${r.category} (${r.count} kayıt)`).join("; ")}.
          Tek tek reddetmek yerine toplu raporlandı — muhtemelen kaynak MES'in tanım farkı.
        </Alert>
      )}

      <ToggleButtonGroup
        size="small" value={sev}
        onChange={(_, v) => v.length && setSev(v)}
      >
        {SEVERITIES.map((s) => (
          <ToggleButton key={s} value={s}>{SEVERITY_META[s].label}</ToggleButton>
        ))}
      </ToggleButtonGroup>

      <Paper sx={{ height: 560 }}>
        <DataGrid
          rows={issues ?? []} columns={cols} loading={isFetching}
          density="compact" pageSizeOptions={[50, 100]}
          initialState={{ pagination: { paginationModel: { pageSize: 50 } } }}
          onRowClick={(p) => setOpenPk(p.row.record_pk)}
          sx={{ cursor: "pointer" }}
        />
      </Paper>
      <Typography variant="caption" color="text.secondary">
        Bir satıra tıklayarak kaydı düzeltebilir, reddedebilir veya (uyarıya rağmen) onaylayabilirsiniz.
      </Typography>

      {openPk !== null && (
        <RecordDialog pk={openPk} onClose={() => setOpenPk(null)} onChanged={refresh} />
      )}
    </Stack>
  );
}

const EDITABLE = [
  "tarih", "vardiya", "is_istasyon_adi", "stok_adi",
  "availability", "performance", "quality", "oee",
  "calisma_sure", "durus_sure", "planli_durus", "plansiz_durus", "uretilen", "hatali",
];

function RecordDialog({ pk, onClose, onChanged }: {
  pk: number; onClose: () => void; onChanged: () => void;
}) {
  const { data, isLoading } = useQuery({
    queryKey: ["record", pk], queryFn: () => getRecordDetail(pk),
  });
  const [edits, setEdits] = useState<Record<string, string>>({});

  const fixMut = useMutation({
    mutationFn: (updates: Record<string, unknown>) => fixRecord(pk, updates),
    onSuccess: () => { onChanged(); onClose(); },
  });
  const rejMut = useMutation({
    mutationFn: () => rejectRecord(pk), onSuccess: () => { onChanged(); onClose(); },
  });
  const apprMut = useMutation({
    mutationFn: () => approveRecord(pk), onSuccess: () => { onChanged(); onClose(); },
  });

  if (isLoading || !data) return null;
  const rec = data.record;
  const issues = data.issues as any[];
  const audit = data.audit as any[];
  const hasReject = issues.some((i) => i.severity === "reject");

  const save = () => {
    const updates: Record<string, unknown> = {};
    Object.entries(edits).forEach(([k, v]) => { updates[k] = v === "" ? null : v; });
    fixMut.mutate(updates);
  };

  // alan -> önerilen değer (varsa)
  const suggestion: Record<string, string> = {};
  issues.forEach((i) => {
    if (i.suggested_value) {
      const targetField = i.fields.split(",")[0];
      suggestion[targetField] = i.suggested_value;
    }
  });

  return (
    <Dialog open onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>
        Kayıt #{rec.source_record_id}{" "}
        <Chip size="small" label={rec.status} sx={{ ml: 1 }} />
      </DialogTitle>
      <DialogContent dividers>
        <Typography variant="subtitle2" fontWeight={700} gutterBottom>Sorunlar</Typography>
        <Stack spacing={0.5} sx={{ mb: 2 }}>
          {issues.map((i) => {
            const m = SEVERITY_META[i.severity];
            return (
              <Box key={i.id}>
                <Chip size="small" color={m.color} label={`${i.rule_code} · ${m.label}`} sx={{ mr: 1 }} />
                {i.message}
              </Box>
            );
          })}
          {!issues.length && <Typography variant="body2" color="text.secondary">Sorun yok.</Typography>}
        </Stack>

        <Typography variant="subtitle2" fontWeight={700} gutterBottom>Alanlar (düzenlenebilir)</Typography>
        <Grid container spacing={1.5}>
          {EDITABLE.map((f) => (
            <Grid size={{ xs: 6, sm: 4 }} key={f}>
              <TextField
                fullWidth size="small" label={f}
                defaultValue={rec[f] ?? ""}
                helperText={suggestion[f] ? `Önerilen: ${suggestion[f]}` : undefined}
                onChange={(e) => setEdits((s) => ({ ...s, [f]: e.target.value }))}
                color={suggestion[f] ? "info" : undefined}
                focused={!!suggestion[f]}
              />
            </Grid>
          ))}
        </Grid>

        {audit.length > 0 && (
          <Box sx={{ mt: 2 }}>
            <Typography variant="subtitle2" fontWeight={700} gutterBottom>
              Düzeltme Geçmişi (audit trail)
            </Typography>
            {audit.map((a) => (
              <Typography key={a.id} variant="caption" display="block" color="text.secondary">
                [{new Date(a.timestamp).toLocaleString("tr-TR")}] {a.actor} · {a.action} ·{" "}
                {a.field}: {a.old_value} → {a.new_value}
              </Typography>
            ))}
          </Box>
        )}
      </DialogContent>
      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button color="error" onClick={() => rejMut.mutate()}>Reddet</Button>
        <Tooltip title={hasReject ? "Hard hatalı kayıt önce düzeltilmeli" : "Uyarıya rağmen temiz kabul et"}>
          <span>
            <Button color="success" disabled={hasReject} onClick={() => apprMut.mutate()}>
              Onayla
            </Button>
          </span>
        </Tooltip>
        <Box flexGrow={1} />
        <Button onClick={onClose}>İptal</Button>
        <Button variant="contained" color="secondary"
          disabled={!Object.keys(edits).length || fixMut.isPending} onClick={save}>
          Kaydet & Yeniden Doğrula
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function Stat({ label, value, color }: { label: string; value: number; color?: string }) {
  return (
    <Paper variant="outlined" sx={{ px: 2, py: 1, minWidth: 110 }}>
      <Typography variant="caption" color="text.secondary">{label}</Typography>
      <Typography variant="h6" fontWeight={700} color={color}>{value}</Typography>
    </Paper>
  );
}
