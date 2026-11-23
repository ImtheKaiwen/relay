import { Component, type ReactNode } from "react";
import { tr } from "../shared/i18n/tr";

interface Props {
  children: ReactNode;
}

interface State {
  failed: boolean;
}

/**
 * Top-level boundary: never renders raw error text or stack traces (they may
 * contain user data); offers a reload instead.
 */
export class ErrorBoundary extends Component<Props, State> {
  override state: State = { failed: false };

  // No componentDidCatch logging: error objects may carry user data (04 §8).
  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  override render(): ReactNode {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="splash" role="alert">
        <div className="stack narrow" style={{ textAlign: "center" }}>
          <div className="brand">{tr.appName}</div>
          <p>{tr.errors.default}</p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              this.setState({ failed: false });
            }}
          >
            {tr.common.retry}
          </button>
        </div>
      </div>
    );
  }
}
