export type UserRole = 'participante' | 'investigador' | 'analista' | 'admin';

export interface AuthUser {
  id: number;
  email: string;
  nombre_display: string;
  rol: UserRole;
  participante_codigo?: string | null;
}

export interface GlobalFilters {
  date_from: string;
  date_to: string;
  facultad: string;
  carrera: string;
  ciclo: string;
  sexo: string;
  categoria_psqi: string;
  pipeline: string;
  dia_semana: string;
}

export interface FilterOptions {
  facultades: string[];
  carreras: { facultad: string; carrera: string }[];
  ciclos: number[];
  sexos: string[];
  categorias_psqi: string[];
  pipelines: string[];
  dias_semana: string[];
  date_range: { min: string | null; max: string | null };
}

export interface RuleAlert {
  regla_id: number;
  codigo_regla: string;
  nombre_regla: string;
  kpi_objetivo: string;
  valor_actual: number | null;
  valor_disparo: string;
  operador: string;
  umbral: number;
  severidad: 'Informativa' | 'Moderada' | 'Critica';
  es_alerta_critica: boolean;
  tipo_recomendacion: string;
  texto_recomendacion: string;
  referencia_cientifica?: string;
}

export interface ReportRow {
  type: 'group' | 'item' | 'subtotal' | 'total';
  label: string;
  values: number[];
  bad: boolean[];
}

export interface ReportData {
  id: string;
  title: string;
  subtitle: string;
  unit: string;
  group_header: string;
  group_start: number;
  group_span: number;
  columns: string[];
  decimals: number[];
  rows: ReportRow[];
  n_sample: number;
  note: string;
}

export interface AiInterpretation {
  interpretacion_id?: number | null;
  modelo_llm: string;
  provider_used: string;
  estado_validacion: 'APROBADA' | 'RECHAZADA';
  resumen_ejecutivo: string;
  componentes_psqi_criticos: string;
  lectura_dti_alps: string;
  plan_accion: string[];
  aviso_no_clinico: string;
}
