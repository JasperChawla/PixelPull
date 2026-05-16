"use client";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FileUpload } from "@/components/file-upload";

export default function UploadPage() {
    const handleFileSelect = (file: File | null) => {
        console.log("Selected file:", file);
    };

    return (
        <div className="p-8 max-w-4xl mx-auto">
            <div className="mb-8">
                <h1 className="text-3xl font-bold tracking-tight">Upload Video</h1>
                <p className="text-muted-foreground mt-2">Add new content to your video library.</p>
            </div>

            <div className="grid gap-8">
                <div className="space-y-4">
                    <h3 className="text-lg font-semibold">Video File</h3>
                    <FileUpload onFileSelect={handleFileSelect} />
                </div>

                <Card>
                    <CardHeader>
                        <CardTitle>Video Details</CardTitle>
                        <CardDescription>Enter the metadata for your video.</CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-6">
                        <div className="space-y-2">
                            <Label htmlFor="title">Name</Label>
                            <Input id="title" placeholder="Enter video name" />
                        </div>

                        <div className="space-y-2">
                            <Label htmlFor="description">Description</Label>
                            <Textarea
                                id="description"
                                placeholder="What is this video about?"
                                className="min-h-[120px]"
                            />
                        </div>

                        <div className="pt-4 flex justify-end gap-4">
                            <Button variant="outline">Cancel</Button>
                            <Button>Upload Video</Button>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </div>
    );
}
