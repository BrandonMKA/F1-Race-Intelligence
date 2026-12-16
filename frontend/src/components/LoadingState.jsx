export default function LoadingState({ message = 'Loading race intelligence…' }) {
  return (
    <div className="status-panel" role="status">
      <div className="loading-spinner" aria-hidden="true" />
      <p>{message}</p>
    </div>
  );
}