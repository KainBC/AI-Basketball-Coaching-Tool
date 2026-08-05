export interface Team {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface TeamMember {
  user_id: string;
  role: "admin" | "coach" | "player";
  invited_at: string;
  accepted_at: string | null;
}

export interface Game {
  id: string;
  team_id: string;
  title: string;
  status: "uploading" | "processing" | "ready" | "failed";
  source_video_key: string | null;
  output_video_key: string | null;
  thumbnail_url: string | null;
  duration_seconds: number | null;
  progress: number | null;
  error_message: string | null;
  recorded_at: string | null;
  created_at: string;
}

export interface Clip {
  id: string;
  game_id: string;
  created_by: string;
  title: string;
  start_time: number;
  end_time: number;
  created_at: string;
}

export interface Reaction {
  id: string;
  user_id: string;
  emoji: string;
}

export interface Comment {
  id: string;
  game_id: string;
  clip_id: string | null;
  author_id: string;
  body: string;
  timestamp_ref: number | null;
  created_at: string;
  reactions: Reaction[];
}

export interface PlaybackUrls {
  source_url: string | null;
  output_url: string;
}

export interface UploadUrlResponse {
  url: string;
  key: string;
}
