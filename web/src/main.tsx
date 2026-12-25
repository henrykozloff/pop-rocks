import "@fontsource-variable/geist/index.css";
import { Component, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app";
import "./style.css";

// Something nobody thought of shouldn't leave an empty window, which has no address bar to start over from
class Safe extends Component<{ children: ReactNode }, { broke: boolean }> {
  state = { broke: false };
  static getDerivedStateFromError = () => ({ broke: true });
  render() {
    if (!this.state.broke) return this.props.children;
    return (
      <main className="panel broke">
        <h1 className="title">Something went wrong on this screen</h1>
        <p className="lead">Your saved buildings and your list are still here.</p>
        <button className="solid" onClick={() => location.assign("./")}>
          Start over
        </button>
      </main>
    );
  }
}

if (navigator.userAgent.includes("Windows")) document.documentElement.classList.add("windows");

createRoot(document.getElementById("root")!).render(
  <Safe>
    <App />
  </Safe>,
);
