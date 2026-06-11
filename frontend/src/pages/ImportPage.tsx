import { useRef, useState } from "react";
import {
  Alert, Box, Button, Chip, LinearProgress, Paper, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, Typography,
} from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import { ImportSummary, previewCsv, uploadCsv } from "../api/client";
import { SEVERITY_META } from "../theme";

type Preview = Awaited<ReturnType<typeof previewCsv>>;

export default function ImportPage() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState<ImportSummary | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);

  const choose = async (f: File) => {
    setError(null); setSummary(null); setFile(f);
    try {
      setPreview(await previewCsv(f));
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "Önizleme başarısız.");
      setPreview(null);
    }
  };

  const doUpload = async () => {
    if (!file) return;
    setBusy(true); setProgress(0); setError(null); setSummary(null);
    try {
      setSummary(await uploadCsv(file, setProgress));
    } catch (e: any) {
      setError(e?.response?.data?.detail ?? "Yükleme başarısız.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Stack spacing={3}>
      <Typography variant="h5" fontWeight={700}>CSV İçe Aktarma</Typography>

      <Paper
        variant="outlined"
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault(); setDrag(false);
          const f = e.dataTransfer.files?.[0];
          if (f) choose(f);
        }}
        sx={{
          p: 5, textAlign: "center", borderStyle: "dashed", borderWidth: 2,
          borderColor: drag ? "secondary.main" : "divider",
          bgcolor: drag ? "action.hover" : "background.paper", cursor: "pointer",
        }}
        onClick={() => inputRef.current?.click()}
      >
        <UploadFileIcon sx={{ fontSize: 48, color: "text.secondary" }} />
        <Typography sx={{ mt: 1 }}>
          CSV dosyasını buraya sürükleyin ya da <b>tıklayıp seçin</b>
        </Typography>
        <input
          ref={inputRef} type="file" accept=".csv" hidden
          onChange={(e) => e.target.files?.[0] && choose(e.target.files[0])}
        />
        {file && <Chip sx={{ mt: 2 }} label={`${file.name} (${(file.size / 1024).toFixed(0)} KB)`} />}
      </Paper>

      {error && <Alert severity="error">{error}</Alert>}

      {preview && (
        <Paper sx={{ p: 2 }}>
          <Typography variant="subtitle1" fontWeight={700} gutterBottom>
            Önizleme — ilk {preview.preview.length} / {preview.total_rows} satır
          </Typography>
          <TableContainer sx={{ maxHeight: 280 }}>
            <Table size="small" stickyHeader>
              <TableHead>
                <TableRow>
                  {preview.columns.map((c) => (
                    <TableCell key={c.key} sx={{ fontWeight: 700, whiteSpace: "nowrap" }}>
                      {c.label}
                    </TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {preview.preview.map((r, i) => (
                  <TableRow key={i}>
                    {preview.columns.map((c) => (
                      <TableCell key={c.key}>{String(r.raw[c.key] ?? "")}</TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          <Button
            variant="contained" color="secondary" sx={{ mt: 2 }}
            disabled={busy} onClick={doUpload} startIcon={<UploadFileIcon />}
          >
            Yükle & Doğrula
          </Button>
        </Paper>
      )}

      {busy && (
        <Box>
          <Typography variant="body2">Yükleniyor… %{progress}</Typography>
          <LinearProgress variant="determinate" value={progress} />
        </Box>
      )}

      {summary && <SummaryReport s={summary} />}
    </Stack>
  );
}

function SummaryReport({ s }: { s: ImportSummary }) {
  if (s.is_duplicate_file) {
    return <Alert severity="warning">{s.message}</Alert>;
  }
  return (
    <Paper sx={{ p: 2 }}>
      <Typography variant="subtitle1" fontWeight={700} gutterBottom>
        Yükleme Özeti — batch #{s.batch_id}
      </Typography>
      <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap sx={{ mb: 2 }}>
        <Stat label="Toplam satır" value={s.total_rows} />
        <Stat label="Import edilen" value={s.imported_rows} />
        <Stat label="Temiz" value={s.clean_rows} color="success.main" />
        <Stat label="Şüpheli" value={s.suspect_rows} color="warning.main" />
        <Stat label="Reddedilen" value={s.rejected_rows} color="error.main" />
        <Stat label="Duplicate" value={s.duplicate_rows} />
      </Stack>

      <Typography variant="subtitle2" fontWeight={700} gutterBottom>
        Tespit edilen kalite sorunları ({s.issue_breakdown.length} tip)
      </Typography>
      <TableContainer>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell sx={{ fontWeight: 700 }}>Kod</TableCell>
              <TableCell sx={{ fontWeight: 700 }}>Şiddet</TableCell>
              <TableCell sx={{ fontWeight: 700 }}>Kategori</TableCell>
              <TableCell sx={{ fontWeight: 700 }} align="right">Adet</TableCell>
              <TableCell sx={{ fontWeight: 700 }}>Önerilen</TableCell>
              <TableCell sx={{ fontWeight: 700 }}>Örnek record_id</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {s.issue_breakdown.map((b) => {
              const meta = SEVERITY_META[b.severity] ?? { label: b.severity, color: "default" as const };
              return (
                <TableRow key={b.rule_code}>
                  <TableCell><b>{b.rule_code}</b></TableCell>
                  <TableCell>
                    <Chip size="small" color={meta.color} label={meta.label} />
                    {b.is_systemic && <Chip size="small" sx={{ ml: 0.5 }} label="SİSTEMİK" />}
                  </TableCell>
                  <TableCell>{b.category}</TableCell>
                  <TableCell align="right">{b.count}</TableCell>
                  <TableCell>{b.suggested_action}</TableCell>
                  <TableCell sx={{ color: "text.secondary", fontSize: 12 }}>
                    {b.sample_record_ids.join(", ")}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </TableContainer>
    </Paper>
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
