import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card";

import { Play } from "lucide-react";

interface VideoCardProps {
    title: string;
    thumbnailUrl?: string;
    duration: string;
    uploadDate: string;
    author: string;
}

export function VideoCard({ title, thumbnailUrl, duration, uploadDate, author }: VideoCardProps) {
    return (
        <Card className="overflow-hidden group cursor-pointer hover:shadow-lg transition-shadow border-muted">
            <div className="aspect-video relative bg-muted flex items-center justify-center overflow-hidden">
                {thumbnailUrl ? (
                    <img src={thumbnailUrl} alt={title} className="w-full h-full object-cover transition-transform group-hover:scale-105" />
                ) : (
                    <Play className="w-12 h-12 text-muted-foreground/50" />
                )}
                <div className="absolute bottom-2 right-2 bg-black/70 text-white text-xs px-1.5 py-0.5 rounded">
                    {duration}
                </div>
            </div>
            <CardContent className="p-4">
                <h3 className="font-semibold text-lg line-clamp-1 leading-none">{title}</h3>
                <p className="text-sm text-muted-foreground mt-1">{author}</p>
            </CardContent>
            <CardFooter className="px-4 pb-4 pt-0 text-xs text-muted-foreground">
                Updated {uploadDate}
            </CardFooter>
        </Card>
    );
}
