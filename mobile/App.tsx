import React, { useState } from "react";
import { SafeAreaView, ScrollView, StyleSheet, Text, TextInput, TouchableOpacity, View } from "react-native";
import { SahaabClient, StudioOverviewPayload } from "./src/api";
import { isRtl, SUPPORTED_LANGUAGES, t } from "./src/i18n";

type Tab = "overview" | "installations" | "snags" | "settings";

export default function App() {
  const [lang, setLang] = useState("en");
  const [tab, setTab] = useState<Tab>("overview");
  const [baseUrl, setBaseUrl] = useState("https://studio.sahaab.app");
  const [overview, setOverview] = useState<StudioOverviewPayload | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const rtl = isRtl(lang);

  async function handleConnect() {
    setStatusMsg("...");
    try {
      const client = new SahaabClient(baseUrl);
      const data = await client.getOverview();
      setOverview(data);
      setStatusMsg("Connected");
    } catch (err) {
      setStatusMsg(String(err));
    }
  }

  return (
    <SafeAreaView style={[styles.root, { direction: rtl ? "rtl" : "ltr" }]}>
      <View style={styles.header}>
        <Text style={styles.brand}>{t(lang, "appTitle")}</Text>
        <Text style={styles.langBadge}>{lang.toUpperCase()}</Text>
      </View>

      <ScrollView contentContainerStyle={styles.body}>
        {tab === "overview" && (
          <View>
            <View style={styles.card}>
              <Text style={styles.label}>{t(lang, "workspaceUrl")}</Text>
              <TextInput value={baseUrl} onChangeText={setBaseUrl} style={styles.input} autoCapitalize="none" />
              <TouchableOpacity style={styles.btn} onPress={handleConnect}>
                <Text style={styles.btnText}>{t(lang, "connect")}</Text>
              </TouchableOpacity>
              {statusMsg ? <Text style={styles.muted}>{statusMsg}</Text> : null}
            </View>
            {overview?.kpis && (
              <View style={styles.kpiRow}>
                <View style={styles.kpiCard}>
                  <Text style={styles.kpiVal}>{overview.kpis.active_projects ?? 0}</Text>
                  <Text style={styles.muted}>Projects</Text>
                </View>
                <View style={styles.kpiCard}>
                  <Text style={styles.kpiVal}>{overview.kpis.scheduled_installations ?? 0}</Text>
                  <Text style={styles.muted}>{t(lang, "upcomingInstalls")}</Text>
                </View>
                <View style={styles.kpiCard}>
                  <Text style={styles.kpiVal}>{overview.kpis.open_snags ?? 0}</Text>
                  <Text style={styles.muted}>{t(lang, "openSnags")}</Text>
                </View>
              </View>
            )}
          </View>
        )}

        {tab === "installations" && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>{t(lang, "upcomingInstalls")}</Text>
            {(overview?.upcoming_installations || []).map((item) => (
              <View key={item.name} style={styles.listRow}>
                <Text style={styles.rowTitle}>{item.installation_title}</Text>
                <Text style={styles.muted}>{item.scheduled_date} · {item.status}</Text>
              </View>
            ))}
          </View>
        )}

        {tab === "snags" && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>{t(lang, "openSnags")}</Text>
            {(overview?.open_snags || []).map((snag) => (
              <View key={snag.name} style={styles.listRow}>
                <Text style={styles.rowTitle}>{snag.snag_title}</Text>
                <Text style={styles.muted}>{snag.severity} · {snag.status}</Text>
              </View>
            ))}
          </View>
        )}

        {tab === "settings" && (
          <View style={styles.card}>
            <Text style={styles.sectionTitle}>{t(lang, "settings")} (41)</Text>
            {SUPPORTED_LANGUAGES.map((opt) => (
              <TouchableOpacity
                key={opt.code}
                style={[styles.langRow, opt.code === lang && styles.langRowActive]}
                onPress={() => setLang(opt.code)}
              >
                <Text style={styles.rowTitle}>{opt.native}</Text>
                <Text style={styles.muted}>{opt.name} ({opt.code})</Text>
              </TouchableOpacity>
            ))}
          </View>
        )}
      </ScrollView>

      <View style={styles.tabBar}>
        {(["overview", "installations", "snags", "settings"] as Tab[]).map((k) => (
          <TouchableOpacity key={k} style={styles.tabBtn} onPress={() => setTab(k)}>
            <Text style={[styles.tabText, tab === k && styles.tabTextActive]}>{t(lang, k)}</Text>
          </TouchableOpacity>
        ))}
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: "#f6f4ef" },
  header: { backgroundColor: "#141923", padding: 16, flexDirection: "row", justifyContent: "space-between", alignItems: "center" },
  brand: { color: "#ffffff", fontSize: 18, fontWeight: "800" },
  langBadge: { color: "#dfae75", fontWeight: "700", fontSize: 12 },
  body: { padding: 16 },
  card: { backgroundColor: "#ffffff", borderRadius: 14, padding: 16, borderWidth: 1, borderColor: "#e2ddd3", marginBottom: 14 },
  label: { fontSize: 12, fontWeight: "600", color: "#475569", marginBottom: 6 },
  input: { borderWidth: 1, borderColor: "#d6d0c4", borderRadius: 8, padding: 10, marginBottom: 12 },
  btn: { backgroundColor: "#c58b4e", padding: 12, borderRadius: 9, alignItems: "center" },
  btnText: { color: "#111827", fontWeight: "700" },
  muted: { color: "#64748b", fontSize: 12, marginTop: 4 },
  kpiRow: { flexDirection: "row", gap: 10 },
  kpiCard: { flex: 1, backgroundColor: "#ffffff", padding: 14, borderRadius: 12, borderWidth: 1, borderColor: "#e2ddd3" },
  kpiVal: { fontSize: 22, fontWeight: "800", color: "#141923" },
  sectionTitle: { fontSize: 16, fontWeight: "700", marginBottom: 10, color: "#141923" },
  listRow: { paddingVertical: 10, borderBottomWidth: 1, borderBottomColor: "#f1ede5" },
  rowTitle: { fontWeight: "600", color: "#141923" },
  langRow: { paddingVertical: 10, paddingHorizontal: 8, borderRadius: 8, borderBottomWidth: 1, borderBottomColor: "#f1ede5" },
  langRowActive: { backgroundColor: "#fdf6ec" },
  tabBar: { flexDirection: "row", backgroundColor: "#ffffff", borderTopWidth: 1, borderTopColor: "#e2ddd3", paddingVertical: 10 },
  tabBtn: { flex: 1, alignItems: "center" },
  tabText: { fontSize: 12, color: "#64748b", fontWeight: "600" },
  tabTextActive: { color: "#c58b4e", fontWeight: "800" },
});
