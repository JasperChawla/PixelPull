import { Input } from "@/components/ui/input";
import { VideoCard } from "@/components/video-card";
import { Search } from "lucide-react";

// Mock Data
const MOCK_VIDEOS = [
  {
    id: 1,
    title: "Project Demo 2024",
    duration: "12:05",
    uploadDate: "2 hours ago",
    author: "Arnav Gautam",
    thumbnailUrl: "https://images.unsplash.com/photo-1626814026160-2237a95fc5a0?q=80&w=2670&auto=format&fit=crop",
  },
  {
    id: 2,
    title: "Team Sync Recording",
    duration: "45:30",
    uploadDate: "Yesterday",
    author: "Engineering Team",
    thumbnailUrl: "https://images.unsplash.com/photo-1542744173-8e7e53415bb0?q=80&w=2670&auto=format&fit=crop",
  },
  {
    id: 3,
    title: "Customer Interview #42",
    duration: "30:00",
    uploadDate: "2 days ago",
    author: "Product Team",
    thumbnailUrl: "https://images.unsplash.com/photo-1557804506-669a67965ba0?q=80&w=2574&auto=format&fit=crop",
  },
  {
    id: 4,
    title: "Feature Walkthrough: Search",
    duration: "05:15",
    uploadDate: "3 days ago",
    author: "Arnav Gautam",
    thumbnailUrl: "https://images.unsplash.com/photo-1516321318423-f06f85e504b3?q=80&w=2670&auto=format&fit=crop",
  },
  {
    id: 5,
    title: "Quarterly Planning",
    duration: "1:15:00",
    uploadDate: "1 week ago",
    author: "Leadership",
    thumbnailUrl: "https://images.unsplash.com/photo-1552664730-d307ca884978?q=80&w=2670&auto=format&fit=crop",
  },
  {
    id: 6,
    title: "Bug Bash Summary",
    duration: "18:20",
    uploadDate: "1 week ago",
    author: "QA Team",
    thumbnailUrl: "https://images.unsplash.com/photo-1517245386807-bb43f82c33c4?q=80&w=2670&auto=format&fit=crop",
  },
];

export default function Home() {
  return (
    <div className="p-8 max-w-7xl mx-auto space-y-12">
      <div className="flex flex-col items-center justify-center space-y-6 mt-12 mb-8">
        <h1 className="text-4xl font-bold tracking-tight text-center">Welcome back, Arnav</h1>
        <div className="relative w-full max-w-2xl">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 h-5 w-5 text-muted-foreground" />
          <Input
            placeholder="Search your video library..."
            className="pl-12 h-14 text-lg bg-secondary/50 border-transparent shadow-sm focus-visible:ring-primary/20"
          />
        </div>
      </div>

      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-semibold tracking-tight">Recent Videos</h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {MOCK_VIDEOS.map((video) => (
            <VideoCard
              key={video.id}
              title={video.title}
              duration={video.duration}
              uploadDate={video.uploadDate}
              author={video.author}
              thumbnailUrl={video.thumbnailUrl}
            />
          ))}
        </div>
      </div>
    </div>
  );
}
