import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Box, Button, Chip, Paper, Stack, Table, TableBody, TableCell,
  TableHead, TableRow, Typography,
} from "@mui/material";
import SendIcon from "@mui/icons-material/Send";
import {
  SubmitResult, getSubmitConfig, getSubmitHistory, getSubmitUnits, runSubmit,
} from "../api/client";
import { SHIFT_LABEL } from "../theme";

const STATUS_COLOR: Record<string, "success" | "warning" | "error" | "default"> = {
  success: "success", pending: "default", skipped: "warning", failed: "error",
};

export default function SubmitPage() {
  const qc = useQueryClient();
  const { data: cfg } = useQuery({ queryKey: ["submitcfg"], queryFn: getSubmitConfig });
  const { data: units } = useQuery({ queryKey: ["submitunits"], queryFn: getSubmitUnits });
  const { data: history } = useQuery({ queryKey: ["submithist"], queryFn: getSubmitHistory });

  const submitMut = useMutation({
    mutationFn: (force: boolean) => runSubmit(force),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["submitunits"] });
      qc.invalidateQueries({ queryKey: ["submithist"] });
    },
  });
  const result = submitMut.data as SubmitResult | undefined;

  const totalUnits = units?.reduce((a, u) => a + u.total_production_units, 0) ?? 0;

  return (
    <Stack spacing={2}>
      <Typography variant="h5" fontWeight={700}>Hedef Sisteme Veri Gönderim</Typography>

      {cfg && (
        <Paper sx={{ p: 2 }}>
          <Stack direction="row" spacing={3} flexWrap="wrap" useFlexGap alignItems="center">
            <Box>
              <Typography variant="caption" color="text.secondary">Endpoint</Typography>
              <Typography variant="body2" fontFamily="monospace">{cfg.submit_url}</Typography>
            </Box>
            <Box>
              <Typography variant="caption" color="text.secondary">API Key (X-Production-Key)</Typography>
              <Typography variant="body2" fontFamily="monospace">{cfg.api_key_masked}</Typography>
            </Box>
            <Chip
              label={cfg.api_key_set ? "Key ayarlı" : "Key ayarlı değil (.env)"}
              color={cfg.api_key_set ? "success" : "warning"} size="small"
            />
            <Chip label={`retry x${cfg.max_retries}`} size="small" variant="outlined" />
          </Stack>
          {!cfg.api_key_set && (
            <Alert severity="warning" sx={{ mt: 1.5 }}>
              <code>.env</code> içinde <code>PRODUCTION_API_KEY</code> ayarlı değil — gerçek
              gönderim 401 döner. Mock endpoint için <code>API_BASE_URL</code>'i webhook.site
              adresi ile değiştirilebilir. Kod değişmez.
            </Alert>
          )}
        </Paper>
      )}

      <Stack direction="row" spacing={2} alignItems="center">
        <Button
          variant="contained" color="secondary" startIcon={<SendIcon />}
          disabled={submitMut.isPending || !units?.length}
          onClick={() => submitMut.mutate(false)}
        >
          {submitMut.isPending ? "Gönderiliyor…" : "Senkronize Et"}
        </Button>
        <Button
          variant="outlined" disabled={submitMut.isPending}
          onClick={() => submitMut.mutate(true)}
        >
          Yeniden Gönder (force)
        </Button>
        <Typography variant="body2" color="text.secondary">
          {units?.length ?? 0} (gün, vardiya) birimi · toplam {totalUnits.toLocaleString("tr-TR")} adet ·
          yalnızca doğrulanmış kayıtlar
        </Typography>
      </Stack>

      {result && (
        <Alert severity={result.failed_count ? "warning" : "success"}>
          Gönderim tamamlandı — <b>{result.success_count}</b> başarılı,{" "}
          <b>{result.failed_count}</b> başarısız, <b>{result.skipped_count}</b> atlandı
          (idempotent) / {result.total_units} birim.
        </Alert>
      )}

      <Paper sx={{ p: 2 }}>
        <Typography variant="subtitle1" fontWeight={700} gutterBottom>
          Gönderim Birimleri (vardiya bazlı agrega)
        </Typography>
        <Table size="small">
          <TableHead>
            <TableRow>
              {["Tarih", "Vardiya", "Makine", "Üretim", "OEE", "Kayıt", "Durum", "submission_id", "Deneme", "Hata"]
                .map((h) => <TableCell key={h} sx={{ fontWeight: 700 }}>{h}</TableCell>)}
            </TableRow>
          </TableHead>
          <TableBody>
            {(units ?? []).map((u) => (
              <TableRow key={`${u.production_date}-${u.shift}`}>
                <TableCell>{u.production_date}</TableCell>
                <TableCell>{SHIFT_LABEL[u.shift]}</TableCell>
                <TableCell>{u.machine_count}</TableCell>
                <TableCell>{u.total_production_units.toLocaleString("tr-TR")}</TableCell>
                <TableCell>{u.oe_value}</TableCell>
                <TableCell>{u.record_count}</TableCell>
                <TableCell>
                  <Chip size="small" color={STATUS_COLOR[u.status] ?? "default"} label={u.status} />
                </TableCell>
                <TableCell>{u.submission_id ?? "—"}</TableCell>
                <TableCell>{u.attempts}</TableCell>
                <TableCell sx={{ color: "error.main", fontSize: 12 }}>{u.error_message ?? ""}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Paper>

      {history && history.length > 0 && (
        <Paper sx={{ p: 2 }}>
          <Typography variant="subtitle1" fontWeight={700} gutterBottom>
            Gönderim Geçmişi (history)
          </Typography>
          <Table size="small">
            <TableHead>
              <TableRow>
                {["Tarih", "Vardiya", "Durum", "HTTP", "submission_id", "Deneme", "Gönderim zamanı"]
                  .map((h) => <TableCell key={h} sx={{ fontWeight: 700 }}>{h}</TableCell>)}
              </TableRow>
            </TableHead>
            <TableBody>
              {history.map((h: any) => (
                <TableRow key={h.id}>
                  <TableCell>{h.production_date}</TableCell>
                  <TableCell>{h.shift}</TableCell>
                  <TableCell>
                    <Chip size="small" color={STATUS_COLOR[h.status] ?? "default"} label={h.status} />
                  </TableCell>
                  <TableCell>{h.http_status ?? "—"}</TableCell>
                  <TableCell>{h.submission_id ?? "—"}</TableCell>
                  <TableCell>{h.attempts}</TableCell>
                  <TableCell>{h.submitted_at ? new Date(h.submitted_at).toLocaleString("tr-TR") : "—"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>
      )}
    </Stack>
  );
}
