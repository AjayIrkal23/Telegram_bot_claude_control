/**
 * One grey key frame of 320 x 192 for each codec, in the order in which they are wanted (contracts 14.2). Made with ffmpeg: libx264 at
 * level 4.0, libvpx, mjpeg. Not smaller, because the video chips of some phones refuse a tiny picture.
 */
export const SAMPLES: { codec: string; data: string }[] = [
  {
    codec: 'avc1.42C028',
    data: `AAAAAWdCwCjaBQZsBEAAAAMAQAAADwPGDKgAAAABaM4PLIAAAAFliIQK8mKAAXk5OTk5OTk5OTk5OTk5OTk5OTk${'6'.repeat(220)}8`,
  },
  { codec: 'avc1.640028', data: 'AAAAAWdkACistAoM2AiAAAADAIAAAB4HjBlQAAAAAWjvDyyLAAABZYiECv/+9nN8JXJY43mS9yy/LoSXL9iDB9aAAMU6CTnq+bu5UUASEAACkh5WGgkNKcR1cQ==' },
  { codec: 'vp8', data: `8A4AnQEqQAHAAAEHCIWFiJmEiAWCAAYWBPcGgWSfa9ub${'Jzh7'.repeat(31)}Jy4A/mgA` },
  {
    codec: 'jpeg',
    data: '/9j/4AAQSkZJRgABAgAAAQABAAD/2wBDAAg+Pkk+SVVVVVVVVWRdZGhoaGRkZGRoaGhwcHCDg4NwcHBoaHBwfHyDg4+Tj4eHg4eTk5ubm7q6srLZ2eD/////xABKAAE'
      + `${'A'.repeat(22)}QE${'A'.repeat(21)}EAE${'A'.repeat(21)}EQE${'A'.repeat(21)}/8AAEQgAwAFAAwEiAAIRAAMRAP/aAAwDAQACEQMRAD8${'A'.repeat(481)}/9k=`,
  },
];
