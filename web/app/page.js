import { loadWeek } from "../lib/store";
import Review from "./review";

export const dynamic = "force-dynamic"; // always read the latest from the database

export default async function Page() {
  let data;
  try {
    data = await loadWeek();
  } catch (error) {
    return (
      <main>
        <h1>Monday list</h1>
        <p className="error">The list could not be loaded. {error.message}</p>
      </main>
    );
  }
  if (!data.week) {
    return (
      <main>
        <h1>{data.agency}</h1>
        <p>No list yet. Run the weekly pipeline first.</p>
      </main>
    );
  }
  return <Review agency={data.agency} week={data.week} accounts={data.accounts} />;
}
