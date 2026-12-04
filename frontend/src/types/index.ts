export type UserRole = 'citizen' | 'admin' | 'worker';

export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  phone?: string | null;
  ward?: string | null;
  employee_code?: string | null;
  zone?: string | null;
  availability_status?: string | null;
}

export interface PrioritySummary {
  total_score: number;
  priority_level: 'Critical' | 'High' | 'Medium' | 'Low';
  is_override: boolean;
  unknown_factors: { factor: string; reason: string }[];
}

export interface PriorityDetail extends PrioritySummary {
  id: string;
  severity_score: number;
  sensitive_proximity_score: number | null;
  traffic_exposure_score: number;
  confirmation_count_score: number;
  issue_age_score: number;
  public_safety_score: number;
  weights_used: Record<string, number>;
  explanations: string[];
  override_reason?: string | null;
  assessed_at: string;
}

export interface AIAnalysis {
  id: string;
  detected_category: string;
  detected_subcategory: string;
  visible_problem: string;
  estimated_severity: string;
  confidence_score: number;
  generated_description: string;
  recommended_action: string;
  adapter_name: string;
  is_simulated: boolean;
  model_disclosure: string;
  analyzed_at?: string;
}

export interface EvidenceItem {
  id: string;
  evidence_type: string;
  image_url: string;
  latitude: number;
  longitude: number;
  caption?: string | null;
  is_stale: boolean;
  uploaded_at: string;
  latest_verified_at?: string | null;
}

export interface DuplicateCandidate {
  master_issue_id: string;
  complaint_code: string;
  title: string;
  category: string;
  status: string;
  supporting_count: number;
  first_reported_at: string;
  distance_meters: number;
  visual_similarity: number;
  category_match: boolean;
  duplicate_confidence: number;
  classification: 'likely_duplicate' | 'uncertain_review' | 'nearby_distinct';
  rationale: string;
  thumbnail_url?: string | null;
}

export interface DuplicateClusterLink {
  id: string;
  master_issue_id: string;
  candidate_issue_id: string;
  other_complaint_code?: string | null;
  other_title?: string | null;
  distance_meters: number;
  visual_similarity: number;
  category_match: boolean;
  duplicate_confidence: number;
  decision_status: string;
  rationale: string;
  created_at: string;
}

export interface AmenityItem {
  id: string;
  name: string;
  amenity_type: 'school' | 'hospital' | 'transit' | 'arterial_road' | string;
  latitude: number;
  longitude: number;
  ward?: string | null;
  road_importance?: string | null;
  distance_meters?: number;
  source_tier: string;
  source_name: string;
  retrieved_at?: string;
}

export interface CivicIssueSummary {
  id: string;
  complaint_code: string;
  title: string;
  description: string;
  category: string;
  subcategory?: string | null;
  severity: 'Critical' | 'High' | 'Medium' | 'Low' | string;
  status: string;
  verification_status: string;
  latitude: number;
  longitude: number;
  address: string;
  ward: string;
  is_master: boolean;
  master_issue_id?: string | null;
  supporting_count: number;
  reopened_count: number;
  evidence_freshness_status: string;
  is_flagged_suspicious: boolean;
  abuse_flags: { code: string; severity: string; message: string }[];
  data_source_tier: string;
  data_source_name: string;
  retrieved_at?: string | null;
  estimated_resolution_at?: string | null;
  created_at: string;
  updated_at: string;
  resolved_at?: string | null;
  latest_verified_at?: string | null;
  department?: { id: string; code: string; name: string } | null;
  priority?: PrioritySummary | null;
  ai_summary?: {
    detected_category: string;
    confidence_score: number;
    is_simulated: boolean;
    adapter_name: string;
  } | null;
  thumbnail_url?: string | null;
  after_thumbnail_url?: string | null;
  evidence_count: number;
  follower_count?: number;
  is_following?: boolean;
  distance_meters?: number;
  work_order?: {
    id: string;
    work_order_code: string;
    status: string;
    urgency: string;
    deadline?: string | null;
    assigned_worker_name?: string | null;
    deadline_status?: 'none' | 'completed' | 'overdue' | 'approaching' | 'on_track';
    remaining_seconds?: number | null;
    is_overdue?: boolean;
    is_approaching?: boolean;
  } | null;
  reporter?: {
    id: string;
    full_name: string;
    email: string;
  };
}

export interface CivicIssueDetail extends CivicIssueSummary {
  navigation_url: string;
  nearby_amenities: AmenityItem[];
  evidence_items: EvidenceItem[];
  ai_analysis?: AIAnalysis | null;
  priority_detail?: PriorityDetail | null;
  work_orders: {
    id: string;
    work_order_code: string;
    status: string;
    urgency: string;
    required_action: string;
    deadline?: string | null;
    completion_notes?: string | null;
    obstacle_notes?: string | null;
    authenticity_check?: {
      status: string;
      visual_similarity: number | null;
      requires_manual_audit: boolean;
      summary: string;
    } | null;
    assigned_worker_id?: string | null;
    assigned_worker_name?: string | null;
    department_name?: string | null;
    created_at: string;
    completed_at?: string | null;
    deadline_status?: 'none' | 'completed' | 'overdue' | 'approaching' | 'on_track';
    remaining_seconds?: number | null;
    is_overdue?: boolean;
    is_approaching?: boolean;
  }[];
  status_history: {
    id: string;
    from_status?: string | null;
    to_status: string;
    changed_by_role: string;
    note?: string | null;
    changed_at: string;
  }[];
  duplicate_cluster: DuplicateClusterLink[];
  merged_child_reports: {
    id: string;
    complaint_code: string;
    title: string;
    created_at: string;
  }[];
  feedback: {
    id: string;
    confirmed_resolved: boolean;
    rating: number;
    comment?: string | null;
    created_at: string;
  }[];
}

export interface WorkerRecommendation {
  worker_id: string;
  worker_name: string;
  employee_code: string;
  department_id?: string | null;
  zone: string;
  availability_status: string;
  active_work_orders: number;
  distance_km?: number | null;
  skills: string[];
  recommendation_score: number;
  reason: string;
}

export interface WorkerWorkOrder {
  id: string;
  work_order_code: string;
  status: string;
  urgency: string;
  required_action: string;
  deadline?: string | null;
  completion_notes?: string | null;
  obstacle_notes?: string | null;
  authenticity_check?: {
    status: string;
    visual_similarity: number | null;
    requires_manual_audit: boolean;
    summary: string;
  } | null;
  created_at?: string | null;
  completed_at?: string | null;
  deadline_status?: 'none' | 'completed' | 'overdue' | 'approaching' | 'on_track';
  remaining_seconds?: number | null;
  is_overdue?: boolean;
  is_approaching?: boolean;
  issue: {
    id: string;
    complaint_code: string;
    title: string;
    description: string;
    category: string;
    severity: string;
    status: string;
    latitude: number;
    longitude: number;
    address: string;
    ward: string;
    navigation_url: string;
    priority_score?: number | null;
    priority_level?: string | null;
    before_images: string[];
    after_images: string[];
  };
}

export interface NotificationItem {
  id: string;
  issue_id?: string | null;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface DeadlineAlertItem {
  work_order_id: string;
  work_order_code: string;
  work_order_status: string;
  urgency: string;
  deadline: string;
  issue_id: string;
  complaint_code: string;
  title: string;
  ward: string;
  assigned_worker_name?: string | null;
  deadline_status: 'overdue' | 'approaching' | 'on_track' | 'completed' | 'none';
  remaining_seconds: number | null;
  is_overdue: boolean;
  is_approaching: boolean;
}

export interface DailyPulseData {
  selected_date: string;
  ward: string;
  available_wards: string[];
  summary: {
    new_reports: number;
    resolved_reports: number;
    critical_issues: number;
    pending_complaints: number;
    total_matching_issues: number;
  };
  daily_trend: {
    date: string;
    label: string;
    new_reports: number;
    resolved_reports: number;
  }[];
  by_category_on_date: { category: string; count: number }[];
  by_ward_snapshot: { ward: string; new_reports: number; pending: number }[];
}

export interface AskCivicAIResponse {
  answer: string;
  mode: 'gemini_civic_ai' | 'data_driven_fallback' | string;
  is_ai_generated: boolean;
  disclosure: string;
  highlights: Record<string, any>[];
  metrics_snapshot: {
    total_master_issues: number;
    unresolved_total: number;
    unresolved_critical_count: number;
    overdue_count: number;
  };
}

export interface PublicTrackIssue {
  id: string;
  complaint_code: string;
  title: string;
  description: string;
  category: string;
  subcategory?: string | null;
  severity: string;
  status: string;
  verification_status: string;
  ward: string;
  area_summary: string;
  department?: { code: string; name: string } | null;
  supporting_count: number;
  follower_count: number;
  progress_percent: number;
  lifecycle_steps: { label: string; completed: boolean; active: boolean }[];
  priority?: { priority_level: string; total_score: number } | null;
  estimated_resolution_at?: string | null;
  created_at: string;
  updated_at: string;
  resolved_at?: string | null;
  before_thumbnail_url?: string | null;
  after_thumbnail_url?: string | null;
  work_order?: {
    work_order_code: string;
    status: string;
    deadline?: string | null;
    deadline_status: string;
    remaining_seconds: number | null;
    is_overdue: boolean;
    is_approaching: boolean;
  } | null;
  status_history: {
    id: string;
    to_status: string;
    changed_by_role: string;
    note?: string | null;
    changed_at: string;
  }[];
  privacy_notice: string;
}
