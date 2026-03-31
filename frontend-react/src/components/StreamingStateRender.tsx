import { useCoAgentStateRender } from "@copilotkit/react-core";

export function StreamingStateRender() {
  useCoAgentStateRender({
    name: "default",
    render: ({ state }) => {
      if (!state?.streaming_text) return null;

      return (
        <div style={{ whiteSpace: "pre-wrap" }}>
          {state.streaming_text}
        </div>
      );
    },
  });

  return null;
}