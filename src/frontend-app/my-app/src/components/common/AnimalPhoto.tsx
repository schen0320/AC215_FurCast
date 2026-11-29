// src/components/common/AnimalPhoto.tsx
// Animal photo; shows the name's initial as a placeholder when there is no photo or it fails to load

import { useState } from "react";

interface AnimalPhotoProps {
  src: string | null; // null = no photo → initials placeholder
  name: string;
  className?: string; // size and corner radius are set by the caller
}

export default function AnimalPhoto({ src, name, className = "" }: AnimalPhotoProps) {
  // Remember whether the image failed to load
  const [failed, setFailed] = useState(false);

  if (failed || !src) {
    return (
      <div
        className={
          "flex items-center justify-center bg-teal-100 font-semibold text-teal-700 " + className
        }
      >
        {name[0]}
      </div>
    );
  }

  return (
    <img
      src={src}
      alt={name}
      onError={() => setFailed(true)}
      className={"object-cover " + className}
    />
  );
}
