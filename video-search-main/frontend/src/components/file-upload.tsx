"use client";

import { useCallback, useState } from "react";
import { useDropzone } from "react-dropzone";
import { CloudUpload, File, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";

interface FileUploadProps {
    onFileSelect: (file: File | null) => void;
}

export function FileUpload({ onFileSelect }: FileUploadProps) {
    const [file, setFile] = useState<File | null>(null);

    const onDrop = useCallback((acceptedFiles: File[]) => {
        if (acceptedFiles.length > 0) {
            const selectedFile = acceptedFiles[0];
            setFile(selectedFile);
            onFileSelect(selectedFile);
        }
    }, [onFileSelect]);

    const removeFile = (e: React.MouseEvent) => {
        e.stopPropagation();
        setFile(null);
        onFileSelect(null);
    };

    const { getRootProps, getInputProps, isDragActive } = useDropzone({
        onDrop,
        maxFiles: 1,
        accept: {
            'video/*': []
        }
    });

    return (
        <div
            {...getRootProps()}
            className={cn(
                "border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition-colors duration-200 ease-in-out",
                isDragActive ? "border-primary bg-primary/10" : "border-muted-foreground/25 hover:border-primary/50 hover:bg-muted/50",
                "flex flex-col items-center justify-center min-h-[300px]"
            )}
        >
            <input {...getInputProps()} />

            {file ? (
                <div className="flex items-center gap-4 p-4 bg-background rounded-lg border shadow-sm max-w-md w-full relative">
                    <div className="p-2 bg-primary/10 rounded-full">
                        <File className="h-6 w-6 text-primary" />
                    </div>
                    <div className="flex-1 min-w-0 text-left">
                        <p className="text-sm font-medium truncate">{file.name}</p>
                        <p className="text-xs text-muted-foreground">{(file.size / (1024 * 1024)).toFixed(2)} MB</p>
                    </div>
                    <Button variant="ghost" size="icon" onClick={removeFile} className="shrink-0 hover:text-destructive">
                        <X className="h-4 w-4" />
                    </Button>
                </div>
            ) : (
                <>
                    <div className="p-4 bg-muted rounded-full mb-4">
                        <CloudUpload className="h-8 w-8 text-muted-foreground" />
                    </div>
                    <h3 className="text-lg font-semibold mb-1">
                        {isDragActive ? "Drop the video here" : "Drag & drop your video here"}
                    </h3>
                    <p className="text-sm text-muted-foreground mb-6">
                        or click to browse from your computer
                    </p>
                    <Button variant="secondary" className="pointer-events-none">
                        Select Video
                    </Button>
                </>
            )}
        </div>
    );
}
