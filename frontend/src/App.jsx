import { useEffect, useState } from "react";
import { Toaster } from "./components/Fun.jsx";
import Shell from "./components/Shell.jsx";
import { currentSession, onAuthChange } from "./lib/auth.js";
import { go, useHashRoute } from "./lib/hooks.js";
import AddGift from "./pages/AddGift.jsx";
import Calendar, { EventDetail } from "./pages/Calendar.jsx";
import DidiPage from "./pages/Didi.jsx";
import Ghar from "./pages/Ghar.jsx";
import GiftDetail from "./pages/GiftDetail.jsx";
import Landing from "./pages/Landing.jsx";
import Login from "./pages/Login.jsx";
import Pile from "./pages/Pile.jsx";

function appPage(route) {
  let m;
  if ((m = route.match(/^\/app\/gift\/([\w-]+)/))) return <GiftDetail id={m[1]} key={m[1]} />;
  if ((m = route.match(/^\/app\/event\/([\w-]+)/))) return <EventDetail id={m[1]} key={m[1]} />;
  if (route.startsWith("/app/add")) return <AddGift />;
  if (route.startsWith("/app/calendar")) return <Calendar />;
  if (route.startsWith("/app/didi")) return <DidiPage />;
  if (route.startsWith("/app/ghar")) return <Ghar />;
  return <Pile />;
}

export default function App() {
  const route = useHashRoute();
  const [session, setSession] = useState(currentSession());
  useEffect(() => onAuthChange(setSession), []);
  const inApp = route.startsWith("/app");

  useEffect(() => {
    if (inApp && !session) go("/login");
  }, [inApp, session]);

  let page;
  if (inApp) page = session ? <Shell route={route} email={session.email}>{appPage(route)}</Shell> : null;
  else if (route.startsWith("/login")) page = <Login />;
  else page = <Landing />;

  return (
    <>
      {page}
      <Toaster />
    </>
  );
}
