import { saveDecision } from "../../../lib/store";

export async function POST(request) {
  try {
    const decision = await saveDecision(await request.json());
    return Response.json({ decision });
  } catch (error) {
    return Response.json({ error: error.message }, { status: 400 });
  }
}
