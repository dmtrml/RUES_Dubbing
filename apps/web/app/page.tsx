import { ProjectDashboard } from "@/components/project-dashboard";
import { getApiHealth } from "@/lib/api";

export default async function Home() {
  const health = await getApiHealth();

  return <ProjectDashboard initialHealth={health} />;
}
