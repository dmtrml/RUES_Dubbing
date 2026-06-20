import { ProjectDashboard } from "@/components/project-dashboard";
import { getApiHealth, getApiPreflight } from "@/lib/api";

export default async function Home() {
  const health = await getApiHealth();
  const preflight = await getApiPreflight();

  return <ProjectDashboard initialHealth={health} initialPreflight={preflight} />;
}
