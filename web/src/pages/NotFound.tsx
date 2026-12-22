import { Link } from "react-router-dom";

export default function NotFound() {
  return (
    <div className="page">
      <h1>Nothing here</h1>
      <p>That page doesn't exist. <Link to="/">Go to today's desk</Link> or open the <Link to="/alerts">alert queue</Link>.</p>
    </div>
  );
}
