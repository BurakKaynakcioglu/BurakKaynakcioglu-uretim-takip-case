import { useEffect, useMemo, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import {
  Box, Button, Chip, FormControl, FormControlLabel, InputLabel, MenuItem,
  OutlinedInput, Paper, Select, Slider, Stack, Switch, TextField, Typography,
} from "@mui/material";
import DownloadIcon from "@mui/icons-material/Download";
import { DataGrid, GridColDef } from "@mui/x-data-grid";
import {
  FilterValues, buildExportUrl, getFilterOptions, getRecords,
} from "../api/client";
import { STATUS_META } from "../theme";

const columns: GridColDef[] = [
  { field: "source_record_id", headerName: "ID", width: 70 },
  { field: "tarih", headerName: "Tarih", width: 110 },
  { field: "vardiya", headerName: "Vardiya", width: 80 },
  { field: "is_istasyon_adi", headerName: "İstasyon", width: 120 },
  { field: "stok_adi", headerName: "Ürün", width: 200 },
  { field: "oee", headerName: "OEE", width: 80, type: "number" },
  { field: "availability", headerName: "A", width: 70, type: "number" },
  { field: "performance", headerName: "P", width: 70, type: "number" },
  { field: "quality", headerName: "Q", width: 70, type: "number" },
  { field: "uretilen", headerName: "Üretilen", width: 90, type: "number" },
  { field: "hatali", headerName: "Hatalı", width: 80, type: "number" },
  {
    field: "status", headerName: "Durum", width: 120,
    renderCell: (p) => {
      const m = STATUS_META[p.value] ?? { label: p.value, color: "default" as const };
      return <Chip size="small" color={m.color} label={m.label} />;
    },
  },
];

export default function FilterPage() {
  const { data: opts } = useQuery({ queryKey: ["options"], queryFn: getFilterOptions });

  const [shifts, setShifts] = useState<number[]>([]);
  const [stations, setStations] = useState<string[]>([]);
  const [product, setProduct] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [oee, setOee] = useState<number[]>([0, 100]);
  const [onlyProblematic, setOnlyProblematic] = useState(false);

  // debounce → anlık ama aşırı istek atmayan filtre
  const [applied, setApplied] = useState<FilterValues>({});
  useEffect(() => {
    const t = setTimeout(() => {
      setApplied({
        shifts: shifts.length ? shifts : undefined,
        stations: stations.length ? stations : undefined,
        product: product || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        oee_min: oee[0] > 0 ? oee[0] : undefined,
        oee_max: oee[1] < 100 ? oee[1] : undefined,
        only_problematic: onlyProblematic || undefined,
      });
    }, 350);
    return () => clearTimeout(t);
  }, [shifts, stations, product, dateFrom, dateTo, oee, onlyProblematic]);

  const { data, isFetching } = useQuery({
    queryKey: ["records", applied],
    queryFn: () => getRecords(applied, 5000),
    placeholderData: keepPreviousData,
  });

  const rows = useMemo(() => data?.items ?? [], [data]);

  return (
    <Stack spacing={2}>
      <Typography variant="h5" fontWeight={700}>Filtre & Sorgu</Typography>

      <Paper sx={{ p: 2 }}>
        <Stack direction="row" spacing={2} flexWrap="wrap" useFlexGap alignItems="center">
          <TextField
            label="Başlangıç" type="date" size="small" InputLabelProps={{ shrink: true }}
            value={dateFrom} onChange={(e) => setDateFrom(e.target.value)}
          />
          <TextField
            label="Bitiş" type="date" size="small" InputLabelProps={{ shrink: true }}
            value={dateTo} onChange={(e) => setDateTo(e.target.value)}
          />

          <FormControl size="small" sx={{ minWidth: 140 }}>
            <InputLabel>Vardiya</InputLabel>
            <Select
              multiple value={shifts} input={<OutlinedInput label="Vardiya" />}
              onChange={(e) => setShifts(e.target.value as number[])}
              renderValue={(s) => (s as number[]).join(", ")}
            >
              {[1, 2, 3].map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
            </Select>
          </FormControl>

          <FormControl size="small" sx={{ minWidth: 200 }}>
            <InputLabel>İstasyon</InputLabel>
            <Select
              multiple value={stations} input={<OutlinedInput label="İstasyon" />}
              onChange={(e) => setStations(e.target.value as string[])}
              renderValue={(s) => (s as string[]).join(", ")}
            >
              {(opts?.stations ?? []).map((s) => <MenuItem key={s} value={s}>{s}</MenuItem>)}
            </Select>
          </FormControl>

          <TextField
            label="Ürün (içerir)" size="small" value={product}
            onChange={(e) => setProduct(e.target.value)}
          />

          <Box sx={{ width: 200 }}>
            <Typography variant="caption" color="text.secondary">
              OEE aralığı: {oee[0]}–{oee[1]}
            </Typography>
            <Slider
              size="small" value={oee} min={0} max={100}
              onChange={(_, v) => setOee(v as number[])} valueLabelDisplay="auto"
            />
          </Box>

          <FormControlLabel
            control={<Switch checked={onlyProblematic}
              onChange={(e) => setOnlyProblematic(e.target.checked)} />}
            label="Sadece sorunlular"
          />

          <Box sx={{ flexGrow: 1 }} />
          <Button
            variant="outlined" startIcon={<DownloadIcon />}
            component="a" href={buildExportUrl(applied)}
          >
            Excel İndir
          </Button>
        </Stack>
      </Paper>

      <Paper sx={{ height: 560 }}>
        <DataGrid
          rows={rows} columns={columns} loading={isFetching}
          density="compact" pageSizeOptions={[50, 100]}
          initialState={{ pagination: { paginationModel: { pageSize: 100 } } }}
        />
      </Paper>
      <Typography variant="caption" color="text.secondary">
        {data?.total ?? 0} kayıt eşleşti (en fazla 5000 gösteriliyor).
      </Typography>
    </Stack>
  );
}
