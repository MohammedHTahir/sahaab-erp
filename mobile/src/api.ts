export interface StudioOverviewPayload {
  kpis?: {
    active_projects?: number;
    design_revisions?: number;
    scheduled_installations?: number;
    open_snags?: number;
  };
  recent_projects?: Array<{ name: string; design_title: string; status: string; design_category: string }>;
  upcoming_installations?: Array<{ name: string; installation_title: string; scheduled_date: string; status: string }>;
  open_snags?: Array<{ name: string; snag_title: string; severity: string; status: string }>;
}

export class SahaabClient {
  private baseUrl: string;
  private authHeader: string | null = null;

  constructor(baseUrl: string, apiKey?: string, apiSecret?: string) {
    this.baseUrl = baseUrl.replace(/\/+$/, "");
    if (apiKey && apiSecret) {
      this.authHeader = `token ${apiKey}:${apiSecret}`;
    }
  }

  private async request<T>(path: string, method: "GET" | "POST" = "GET", body?: Record<string, unknown>): Promise<T> {
    const headers: Record<string, string> = { Accept: "application/json" };
    if (this.authHeader) headers.Authorization = this.authHeader;
    if (body) headers["Content-Type"] = "application/json";
    const resp = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers,
      body: body ? JSON.stringify(body) : undefined,
    });
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status}`);
    }
    const data = await resp.json();
    return (data && data.message !== undefined ? data.message : data) as T;
  }

  getOverview(): Promise<StudioOverviewPayload> {
    return this.request<StudioOverviewPayload>("/api/method/sahaab.api.dashboard.get_overview_data");
  }

  setUserLanguage(language: string): Promise<{ updated: boolean; language: string }> {
    return this.request("/api/method/sahaab.i18n.set_user_language", "POST", { language });
  }
}
